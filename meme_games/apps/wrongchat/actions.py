from meme_games.core import DI
from meme_games.domain import Lobby, LobbyMember, LobbyService, is_host, is_player
from ..shared.actions import ActionResult, GameActions
from .domain import MAX_PLAYERS, MIN_PLAYERS, Phase, WrongChatState


def players(lobby: Lobby) -> list[LobbyMember]:
    return [member for member in lobby.sorted_members() if member.is_player]


def player_ids(lobby: Lobby) -> list[str]:
    return [p.uid for p in players(lobby)]


class WrongChatActions(GameActions):
    async def join(self, lobby: Lobby, member: LobbyMember):
        self.require_free(member, lobby)

        def mutate():
            if not member or member.is_player or lobby.locked or lobby.state.phase != Phase.WAITING:
                return False
            if len(players(lobby)) >= MAX_PLAYERS: return False
            member.play()
            return True

        return await self._change(lobby, mutate, 'Joined', 'roster', 'No open seats right now')

    async def select_pack(self, lobby, member, pack_id):
        return await self._change(lobby,
            lambda: is_host(member) and lobby.state.select_pack(pack_id, player_ids(lobby)),
            'Deck selected', rejected='Only the host can choose a deck before the match')

    async def set_skip_seen(self, lobby, member, skip_seen: bool):
        def mutate():
            state = lobby.state
            if not is_host(member) or state.phase != Phase.WAITING: return False
            state.skip_seen = skip_seen
            return True

        return await self._change(lobby, mutate, 'Settings updated',
                                  rejected='Only the host can change this before the match')

    async def set_rounds(self, lobby: Lobby[WrongChatState], member: LobbyMember, rounds: int) -> ActionResult:
        def mutate() -> bool:
            if not is_host(member) or lobby.state.phase != Phase.WAITING or rounds < 1:
                return False
            lobby.state.pairs_for_rounds(rounds, player_ids(lobby))
            lobby.state.total_rounds = rounds
            return True

        return await self._change(lobby, mutate, 'Rounds updated', 'rounds')

    async def start(self, lobby: Lobby[WrongChatState], member: LobbyMember, rounds: int):
        self.require_free(member, lobby)

        def mutate():
            if not is_host(member) or not lobby.state.start(player_ids(lobby), rounds):
                return False
            lobby.lock()
            return True

        return await self._change(lobby, mutate, 'Game started',
                                  rejected=f'The host needs {MIN_PLAYERS}–{MAX_PLAYERS} players '
                                           'and at least one round to start')

    async def answer(self, lobby, member, text, round_id):
        return await self._change(lobby,
            lambda: is_player(member) and lobby.state.answer(member.uid, text, round_id),
            'Answer sent', 'answer', 'Send one non-empty answer of up to 160 characters this round')

    async def vote(self, lobby, member, target, round_id):
        def mutate():
            if not is_player(member) or not lobby.state.vote(member.uid, target, round_id): return False
            if lobby.state.finished: lobby.unlock()
            return True

        return await self._change(lobby, mutate, 'Vote locked', 'vote', 'Choose another player once this round')

    async def advance(self, lobby, member, round_id):
        return await self._change(lobby,
            lambda: is_host(member) and lobby.state.next_round(round_id),
            'Round started', rejected='Only the host can deal after a reveal')

    async def restart(self, lobby, member, round_id):
        def mutate():
            if not is_host(member) or not round_id or round_id != lobby.state.round_id: return False
            lobby.state.restart()
            lobby.unlock()
            # Keep seats through reloads, but never carry an absent player into a new match.
            for player in players(lobby):
                if not player.is_connected and not player.is_host: player.spectate()
            return True

        return await self._change(lobby, mutate, 'Back in the lobby', 'roster',
                                  'Only the host can reset this match')


wrongchat_actions = WrongChatActions(DI.get(LobbyService))
