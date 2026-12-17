import asyncio
from collections import defaultdict
from dataclasses import dataclass

from meme_games.domain import ELSEWHERE, Lobby, LobbyMember, LobbyService, lobby_events

__all__ = ['ActionRejected', 'ActionResult', 'GameActions']


class ActionRejected(ValueError): pass


@dataclass(frozen=True)
class ActionResult:
    ok: bool
    message: str
    revision: int


# TODO: Route Alias mutations through this boundary before adding agent support.
# TODO: Do the same for Video if it gains server-side gameplay mutations.
class GameActions:
    """Serialize, persist, and publish game mutations."""

    def __init__(self, lobbies: LobbyService):
        self.lobbies = lobbies
        self._locks = defaultdict(asyncio.Lock)
        lobbies.on_forget.append(lambda lobby_id: self._locks.pop(lobby_id, None))

    @staticmethod
    def _claim_timer(state, token: int) -> bool:
        '''True the first time this state object arms `token`. A new lobby does not inherit it.'''
        if getattr(state, '_watched_token', None) == token: return False
        state._watched_token = token
        return True

    async def _change(
        self, lobby: Lobby, mutate, message: str, topic: str | tuple[str, ...] = 'game',
        rejected='Action is not legal now',
    ) -> ActionResult:
        topics = (topic,) if isinstance(topic, str) else tuple(topic)
        async with self._locks[lobby.id]:
            if not mutate(): raise ActionRejected(rejected() if callable(rejected) else rejected)
            self.lobbies.update(lobby)
            event = await lobby_events.publish(lobby, *topics)
            return ActionResult(True, message, event.revision)

    def require_free(self, member: LobbyMember, lobby: Lobby) -> None:
        '''A person still sitting in another lobby cannot take a seat or start here.'''
        if member is not None and self.lobbies.elsewhere(member.uid, lobby.id):
            raise ActionRejected(ELSEWHERE)
