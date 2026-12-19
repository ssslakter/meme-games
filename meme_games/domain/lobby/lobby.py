
__all__ = ['Lobby', 'LobbyRepo', 'MemberRepo', 'is_player', 'is_host', 'ChatMessage',
           'GameSpec', 'GAME_REGISTRY', 'register_game', 'BASIC_GAME', 'CHAT_MAX']

import json
from typing import Any, Generic, TypeVar

from meme_games.core import *

StateT = TypeVar('StateT', default=Any)
from ..user import *
from .member import *


logger = logging.getLogger(__name__)


@dataclass
class GameSpec:
    '''How a lobby runs one game: what its state looks like and whether it outlives memory.'''
    name: str
    state_cls: Optional[type] = None
    persist: bool = False

    def new_state(self): return self.state_cls() if self.state_cls else None

    def to_dict(self, state) -> dict:
        return state.to_dict() if hasattr(state, 'to_dict') else asdict(state)

    def from_dict(self, data: dict):
        if hasattr(self.state_cls, 'from_dict'): return self.state_cls.from_dict(data)
        return self.state_cls(**data)


CHAT_MAX, CHAT_HISTORY = 500, 200


@dataclass
class ChatMessage:
    '''One line of lobby talk. Kept in memory only - it is chatter, not game state.'''
    uid: str
    name: str
    text: str
    at: dt.datetime = field(default_factory=lambda: dt.datetime.now().astimezone())

    def to_dict(self):
        return {'uid': self.uid, 'name': self.name, 'text': self.text, 'at': self.at.isoformat()}


BASIC_GAME = 'lobby'
GAME_REGISTRY: dict[str, GameSpec] = {BASIC_GAME: GameSpec(BASIC_GAME)}


def register_game(name: str, state_cls: Optional[type] = None, persist: bool = False) -> GameSpec:
    '''Register a game a lobby can switch to. `persist` keeps its state in the database.'''
    GAME_REGISTRY[name] = GameSpec(name, state_cls, persist)
    return GAME_REGISTRY[name]



@dataclass
class Lobby(Model, Generic[StateT]):
    '''A room of members that can switch between games, keeping everyone in place.'''
    _ignore = ('members', 'host', 'states', 'chat')

    id: str = field(default_factory=random_id)
    locked: bool = False # TODO move locked to game state
    host: Optional[LobbyMember] = None
    members: dict[str, LobbyMember] = field(default_factory=dict)
    last_active: dt.datetime = field(default_factory=dt.datetime.now)
    game_started_at: Optional[dt.datetime] = None
    current_game: str = BASIC_GAME
    states: dict[str, Any] = field(default_factory=dict)
    states_json: str = ''
    persistent: bool = False # whether the lobby should be saved in the database
    revision: int = 0
    allow_agents: bool = False
    hidden_from_monitor: bool = False
    chat: list[ChatMessage] = field(default_factory=list)

    def __post_init__(self):
        # Existing rows have NULL when the visibility column is first added.
        self.hidden_from_monitor = bool(self.hidden_from_monitor)
        if isinstance(self.last_active, str):
            self.last_active = dt.datetime.fromisoformat(self.last_active)
        if isinstance(self.game_started_at, str):
            self.game_started_at = dt.datetime.fromisoformat(self.game_started_at)

    @property
    def state(self) -> StateT:
        '''State of the game currently being played, or None for a plain lobby.'''
        return self.states.get(self.current_game)

    def play_game(self, name: str) -> Any:
        '''Switch to `name`, keeping every member and the state of the game they left.'''
        if name not in GAME_REGISTRY: raise ValueError(f'Unknown game {name}, available: {list(GAME_REGISTRY)}')
        self.current_game = name
        self.game_started_at = None if name == BASIC_GAME else dt.datetime.now()
        if name not in self.states:
            state = GAME_REGISTRY[name].new_state()
            if state is not None: self.states[name] = state
        return self.state

    def sorted_members(self):
        '''lobby members sorted by `joined_at` date'''
        for m in sorted(self.members.values(), key=lambda m: m.joined_at): yield m

    def set_host(self, member: LobbyMember):
        '''Sets a member as the lobby host.'''
        if self.host: self.host.is_host_ = False
        member.is_host_ = True
        self.host = member

    def transfer_host(self, uid: str) -> bool:
        '''Hand the host seat to another member already in the lobby.'''
        member = self.members.get(uid)
        if not member or member is self.host: return False
        self.set_host(member)
        return True

    def create_member(self, user: User, send: FunctionType = None, **kwargs) -> LobbyMember:
        '''Create a new member and add it to the lobby'''
        self.last_active = dt.datetime.now()
        m = LobbyMember(user=user, send=send, **kwargs)
        self.add_member(m)
        return m

    def ensure_host(self) -> Optional[LobbyMember]:
        '''Fill a vacant host seat with the longest-standing member.

        Every control in the lobby - start, restart, settings, switch game - is
        host-only, so a lobby whose host walked out could not be played or even
        reset by the people still sitting in it.'''
        if self.host and self.host.uid in self.members: return self.host
        self.host = None
        if successor := next(self.sorted_members(), None): self.set_host(successor)
        return self.host

    def add_member(self, member: LobbyMember):
        '''Adds a member to the lobby.'''
        member.lobby_id = self.id
        self.members[member.uid] = member
        self.ensure_host()

    def get_member(self, uid: str) -> Optional[LobbyMember]:
        self.last_active = dt.datetime.now()
        return self.members.get(uid)

    def remove_member(self, uid: str) -> Optional[LobbyMember]:
        '''Removes a member from the lobby and from every game state.'''
        self.last_active = dt.datetime.now()
        for state in self.states.values():
            if hasattr(state, 'remove_player'): state.remove_player(uid)
        gone = self.members.pop(uid, None)
        if gone: gone.is_host_ = False
        self.ensure_host()
        return gone

    def say(self, member, text: str) -> Optional[ChatMessage]:
        '''Everyone in the lobby hears this, whichever game is being played.'''
        text = ' '.join(str(text or '').split())
        if not 1 <= len(text) <= CHAT_MAX: return None
        self.last_active = dt.datetime.now()
        self.chat.append(ChatMessage(member.uid, member.name, text))
        del self.chat[:-CHAT_HISTORY]
        return self.chat[-1]

    def lock(self): self.locked = True
    def unlock(self): self.locked = False

    def reset_game(self) -> bool:
        '''Abandon a round in progress. A game whose player left cannot be finished.'''
        if not self.locked: return False
        if hasattr(self.state, 'restart'): self.state.restart()
        self.unlock()
        return True

    @fc.delegates(create_member)
    def get_or_create_member(self, user: User, **kwargs) -> LobbyMember:
        '''get member from the lobby or create a new with `create_member`'''
        self.last_active = dt.datetime.now()
        m = self.members.get(user.uid)
        if not m: m = self.create_member(user, **kwargs)
        return m

    def dump_states(self) -> str:
        '''Serialize the states of games that asked to be persisted.'''
        data = {name: GAME_REGISTRY[name].to_dict(state) for name, state in self.states.items()
                if GAME_REGISTRY[name].persist}
        return json.dumps(data) if data else ''

    def load_states(self):
        '''Rebuild persisted game states from `states_json`.'''
        for name, data in json.loads(self.states_json or '{}').items():
            spec = GAME_REGISTRY.get(name)
            if spec and spec.state_cls: self.states[name] = spec.from_dict(data)
        if self.current_game in self.states: return
        spec = GAME_REGISTRY.get(self.current_game)
        if not spec: return
        state = spec.new_state()
        if state is not None: self.states[self.current_game] = state


class LobbyRepo(DataRepository[Lobby]):
    '''Class to manage lobbies'''

    def _set_tables(self):
        self.lobbies: fl.Table = self.db.t.lobbies.create(**Lobby.columns(), pk='id',
                                                          transform=True, if_not_exists=True)
        if 'game_started_at' not in self.lobbies.columns_dict:
            self.db.q(f'ALTER TABLE {self.lobbies} ADD COLUMN game_started_at TEXT')
            self.db.q(f'UPDATE {self.lobbies} SET game_started_at = last_active WHERE game_started_at IS NULL')
            self.lobbies = self.db.t.lobbies
        return self.lobbies

    def update(self, lobby: Lobby):
        '''Updates a lobby, its members and its game states in the database.'''
        DI.get(MemberRepo).upsert_all(lobby.members.values())
        lobby.states_json = lobby.dump_states()
        return super().update(lobby)

    def insert(self, lobby: Lobby):
        lobby.states_json = lobby.dump_states()
        return super().insert(lobby)

    def get(self, id: str) -> Optional[Lobby]:
        '''Retrieves a lobby, its members and its game states from the database.'''
        if id not in self.lobbies: return
        lobby = Lobby.from_dict(self.lobbies.get(id))
        lobby.members = {m.user_uid: m for m in DI.get(MemberRepo).get_all(id)}
        hosts = [m for m in lobby.members.values() if m.is_host]
        if hosts: lobby.host = hosts[0]
        lobby.ensure_host()
        lobby.load_states()
        return lobby

    def delete(self, id: str):
        # Session handles, members and event history have no meaning after their lobby is gone.
        for table in ('agent_player_sessions', 'lobby_events'):
            if table in self.db.t: self.db.q(f'DELETE FROM {table} WHERE lobby_id = ?', [id])
        self.db.q(f'DELETE FROM {DI.get(MemberRepo).members} WHERE lobby_id = ?', [id])
        if id in self.lobbies: return super().delete(id)

    def ids(self) -> list[str]: return [el['id'] for el in self.lobbies(select='id', as_cls=False)]

    def delete_stale(self, cutoff: dt.datetime, keep: set[str] = frozenset()) -> int:
        '''Deletes lobbies (and their members) that were last active before `cutoff`.'''
        if 'lobby_events' in self.db.t:
            self.db.q('DELETE FROM lobby_events WHERE created_at < ?', [cutoff.isoformat()])
        ids = [r['id'] for r in self.db.q(f'select id from {self.lobbies} where last_active < ?',
                                          [cutoff.isoformat()]) if r['id'] not in keep]
        if not ids: return 0
        qs = ','.join('?' * len(ids))
        members = DI.get(MemberRepo).members
        self.db.q(f'delete from {members} where lobby_id in ({qs})', ids)
        for table in ('agent_player_sessions', 'lobby_events'):
            if table in self.db.t: self.db.q(f'delete from {table} where lobby_id in ({qs})', ids)
        self.db.q(f'delete from {self.lobbies} where id in ({qs})', ids)
        return len(ids)


def is_player(u: LobbyMember|User): return isinstance(u, LobbyMember) and u.is_player

def is_host(u: LobbyMember|User): return isinstance(u, LobbyMember) and u.is_host
