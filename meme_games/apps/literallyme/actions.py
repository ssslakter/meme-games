from meme_games.core import DI
from meme_games.domain import Lobby as _Lobby, LobbyMember, LobbyService, is_host, is_player
from ..shared.actions import ActionRejected, GameActions
from ..word_packs.domain import WordPackRepo
from .domain import LITERALLYME, MAX_ROUNDS_PER_PLAYER, LiterallyMePhase, LiterallyMeState

Lobby = _Lobby[LiterallyMeState]
NO_UNSEEN = 'No unseen questions left. Choose another deck or allow repeats.'


class LiterallyMeActions(GameActions):
    def __init__(self, lobbies: LobbyService, wordpacks: WordPackRepo):
        super().__init__(lobbies)
        self.wordpacks = wordpacks

    async def join(self, lobby: Lobby, member: LobbyMember):
        self.require_free(member, lobby)

        def mutate():
            if not member or lobby.locked or member.is_player: return False
            if lobby.state.phase != LiterallyMePhase.WAITING: return False
            member.play()
            return True

        return await self._change(lobby, mutate, 'Joined the game', 'roster', 'Cannot join now')

    async def start(self, lobby: Lobby, member: LobbyMember):
        self.require_free(member, lobby)

        def mutate():
            uids = [p.uid for p in lobby.sorted_members() if p.is_player]
            if not is_host(member) or not lobby.state.can_start(uids): return False
            if not lobby.state.start(uids): raise ActionRejected(NO_UNSEEN)
            lobby.lock()
            return True

        return await self._change(lobby, mutate, 'Game started',
                                  rejected='The host needs at least three players and a question deck to start')

    async def answer(self, lobby: Lobby, member: LobbyMember, round_id: str, text: str):
        def rejected():
            if not is_player(member) or lobby.state.round_id != round_id: return 'Cannot answer this round'
            return lobby.state.answer_rejection(member.uid, text)

        def mutate():
            return (is_player(member) and lobby.state.round_id == round_id
                    and lobby.state.answer(member.uid, text))

        return await self._change(lobby, mutate, 'Answer submitted', 'answer', rejected)

    async def vote(self, lobby: Lobby, member: LobbyMember, round_id: str, choice: int):
        def mutate():
            if not is_player(member) or lobby.state.round_id != round_id: return False
            if not lobby.state.vote(member.uid, choice): return False
            if lobby.state.finished: lobby.unlock()
            return True

        return await self._change(lobby, mutate, 'Guess submitted', 'vote', 'Cannot make that guess now')

    async def advance(self, lobby: Lobby, member: LobbyMember, round_id: str):
        def mutate():
            state = lobby.state
            if not is_host(member) or state.round_id != round_id: return False
            if state.phase != LiterallyMePhase.REVEAL or state.finished: return False
            if not state.next_round(): raise ActionRejected(NO_UNSEEN)
            return True

        return await self._change(lobby, mutate, 'Next round',
                                  rejected='Only the host can deal a new question after the reveal')

    async def restart(self, lobby: Lobby, member: LobbyMember):
        def mutate():
            if not is_host(member): return False
            # A dropped socket can reconnect mid-round. Only a host reset frees its seat.
            for player in lobby.members.values():
                if player.is_player and not player.is_host and not player.is_connected:
                    player.spectate()
            lobby.state.restart()
            lobby.unlock()
            return True

        return await self._change(lobby, mutate, 'Game restarted', ('roster', 'game'),
                                  'Only the host can restart')

    async def select_pack(self, lobby: Lobby, member: LobbyMember, pack_id: str):
        def mutate():
            return is_host(member) and lobby.state.select_pack(self.wordpacks.get_by_id(pack_id, LITERALLYME))

        return await self._change(lobby, mutate, 'Question deck selected',
                                  rejected='The host can choose a nonempty deck before or between rounds')

    async def update_settings(self, lobby: Lobby, member: LobbyMember, rounds_per_player: int,
                              skip_seen: bool = False):
        def mutate():
            state = lobby.state
            if not is_host(member) or not state.can_change_pack(): return False
            if rounds_per_player != state.rounds_per_player and not state.set_rounds_per_player(rounds_per_player):
                return False
            state.skip_seen = skip_seen
            return True

        return await self._change(lobby, mutate, 'Settings updated',
                                  rejected=f'The host can set 1 to {MAX_ROUNDS_PER_PLAYER} rounds per player before play')


literallyme_actions = LiterallyMeActions(DI.get(LobbyService), DI.get(WordPackRepo))
