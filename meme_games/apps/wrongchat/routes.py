from typing import Any

from meme_games.core import APIRouter, DI, Redirect, Request, add_toast, random_id
from meme_games.domain import Lobby, LobbyMember, User, LobbyChanged, LobbyService, is_host, lobby_events, notify_all
from ..shared.actions import ActionRejected
from ..shared.spectators import register_game_view
from ..shared.utils import (client_ip, fresh_lobby_redirect, lobby_state, new_lobby_options,
                            register_game_page, register_route)
from ..shared.ws_route import lobby_ws
from .actions import wrongchat_actions
from .components import DeckChoices, Game, MainBlock, MatchSettings, Progress
from .domain import DEFAULT_ROUNDS, WRONGCHAT, PackError, Phase

rt = APIRouter('/wrongchat')
register_route(rt)
ws_url = lobby_ws('/wrongchat')


@rt('/{lobby_id}', methods=['get'])
def index(req: Request, lobby_id: str = None):
    if not lobby_id: return fresh_lobby_redirect(index.to(lobby_id=random_id()), req)
    user = req.state.user
    options = new_lobby_options(req)
    lobby, created = DI.get(LobbyService).get_or_create(
        user, lobby_id, WRONGCHAT, persistent=True, ip=client_ip(req), **options)
    if created:
        DI.get(LobbyService).update(lobby)
        if options: return Redirect(index.to(lobby_id=lobby.id))
    req.session['lobby_id'] = lobby.id
    return MainBlock(lobby.get_member(user.uid), lobby)


async def _act(req, action, *args):
    lobby, _, member = lobby_state(req, WRONGCHAT)
    try: await action(lobby, member, *args)
    except (ActionRejected, PackError) as error: return add_toast(req.session, str(error), 'error')


@rt.post('/actions/play')
async def play(req: Request):
    return await _act(req, wrongchat_actions.join)


@rt.get('/actions/packs')
def packs(req: Request):
    lobby, state, member = lobby_state(req, WRONGCHAT)
    if is_host(member) and state.phase == Phase.WAITING: return DeckChoices(lobby)


@rt.post('/actions/select_pack')
async def select_pack(req: Request, id: str):
    return await _act(req, wrongchat_actions.select_pack, id)


@rt.post('/actions/skip_seen')
async def skip_seen(req: Request, skip_seen: bool = False):
    return await _act(req, wrongchat_actions.set_skip_seen, skip_seen)


@rt.post('/actions/rounds')
async def rounds(req: Request, rounds: int) -> Any:
    return await _act(req, wrongchat_actions.set_rounds, rounds)


@rt.post('/actions/start_game')
async def start_game(req: Request, rounds: int = DEFAULT_ROUNDS):
    return await _act(req, wrongchat_actions.start, rounds)


@rt.post('/actions/answer')
async def answer(req: Request, text: str, round_id: str):
    return await _act(req, wrongchat_actions.answer, text, round_id)


@rt.post('/actions/vote')
async def vote(req: Request, target: str, round_id: str):
    return await _act(req, wrongchat_actions.vote, target, round_id)


@rt.post('/actions/advance')
async def advance(req: Request, round_id: str):
    return await _act(req, wrongchat_actions.advance, round_id)


@rt.post('/actions/restart_game')
async def restart_game(req: Request, round_id: str):
    return await _act(req, wrongchat_actions.restart, round_id)


def wrongchat_view(receiver: LobbyMember | User, lobby: Lobby, **kwargs: Any) -> tuple:
    return Game(receiver, lobby, **kwargs), MatchSettings(receiver, lobby, hx_swap_oob='true')


def _render(event: LobbyChanged, lobby: Lobby) -> Any:
    if event.game != WRONGCHAT or 'roster' in event.topics: return
    if 'rounds' in event.topics:
        return notify_all(lobby, lambda r, l: MatchSettings(r, l, hx_swap_oob='true'),
                          filter_fn=lambda m: not m.is_host)
    if not event.topics & {'answer', 'vote', 'game'}: return

    def update(receiver: LobbyMember, lobby: Lobby) -> Any:
        # Never replace someone else's unfinished reply or selected radio button.
        state = lobby.state
        if ('answer' in event.topics and state.phase == Phase.WRITING and receiver.uid not in state.answers
                or 'vote' in event.topics and state.phase == Phase.VOTING and receiver.uid not in state.votes):
            return Progress(state, hx_swap_oob='true')
        return wrongchat_view(receiver, lobby, hx_swap_oob='true')

    return notify_all(lobby, update)


lobby_events.subscribe(_render)
register_game_view(WRONGCHAT, wrongchat_view)
register_game_page(WRONGCHAT, 'Wrong Chat', lambda lobby_id: index.to(lobby_id=lobby_id))
