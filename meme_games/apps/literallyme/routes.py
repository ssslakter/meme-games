from meme_games.core import APIRouter, DI, Redirect, Request, add_toast, random_id
from meme_games.domain import Lobby, LobbyChanged, LobbyService, lobby_events, notify_all
from ..shared.actions import ActionRejected
from ..shared.spectators import register_game_view
from ..shared.utils import (client_ip, fresh_lobby_redirect, lobby_state, new_lobby_options,
                            register_game_page, register_route)
from ..shared.ws_route import lobby_ws
from ..word_packs.components import wordpack_manager
from .actions import literallyme_actions as actions
from .components import (AnswerArea, Ballot, Game, LiterallyMeSettings, MainBlock,
                         PackSelectContents, SelectEditor, Status)
from .domain import LITERALLYME, LiterallyMePhase as Phase, LiterallyMeState

rt = APIRouter('/literallyme')
register_route(rt)
lobby_service = DI.get(LobbyService)


@rt('/{lobby_id}', methods=['get'])
def index(req: Request, lobby_id: str = None):
    if not lobby_id: return fresh_lobby_redirect(index.to(lobby_id=random_id()), req)
    user = req.state.user
    options = new_lobby_options(req)
    lobby, created = lobby_service.get_or_create(
        user, lobby_id, LITERALLYME, persistent=True, ip=client_ip(req), **options)
    if created:
        lobby_service.update(lobby)
        if options: return Redirect(index.to(lobby_id=lobby.id))
    req.session['lobby_id'] = lobby.id
    return MainBlock(lobby.get_member(user.uid) or user, lobby)


async def perform(req, action, *args):
    lobby, _, member = lobby_state(req, LITERALLYME)
    try: await action(lobby, member, *args)
    except ActionRejected as error: return add_toast(req.session, str(error), 'error')


@rt
async def play(req: Request): return await perform(req, actions.join)


@rt
async def start_game(req: Request): return await perform(req, actions.start)


@rt
async def answer(req: Request, round_id: str, text: str):
    return await perform(req, actions.answer, round_id, text)


@rt
async def vote(req: Request, round_id: str, choice: int):
    return await perform(req, actions.vote, round_id, choice)


@rt
async def advance(req: Request, round_id: str): return await perform(req, actions.advance, round_id)


@rt
async def restart_game(req: Request): return await perform(req, actions.restart)


@rt
async def update_settings(req: Request, rounds_per_player: int, skip_seen: bool = False):
    return await perform(req, actions.update_settings, rounds_per_player, skip_seen)


@rt
def editor_readonly(req: Request, id: str):
    _, state, member = lobby_state(req, LITERALLYME)
    return SelectEditor(member, wordpack_manager.get_by_id(id, LITERALLYME), state)


@rt
def pack_select(req: Request):
    _, state, member = lobby_state(req, LITERALLYME)
    return PackSelectContents(member, state)


@rt
async def select_pack(req: Request, id: str): return await perform(req, actions.select_pack, id)


def literallyme_view(receiver, lobby, **kwargs):
    return Game(receiver, lobby, **kwargs), LiterallyMeSettings(receiver, lobby, hx_swap_oob='true')


def render_update(receiver, lobby: Lobby[LiterallyMeState], topics):
    """Update only the count for players still typing. Never send anyone else's pending answer."""
    state = lobby.state
    if 'answer' in topics and state.phase == Phase.WRITING:
        status = Status(state, hx_swap_oob='outerHTML')
        if receiver.uid not in state.answers: return status
        return status, AnswerArea(receiver, lobby, hx_swap_oob='outerHTML')
    if 'vote' in topics and state.phase == Phase.VOTING:
        status = Status(state, hx_swap_oob='outerHTML')
        if receiver.uid not in state.votes: return status
        return status, Ballot(receiver, lobby, hx_swap_oob='outerHTML')
    return literallyme_view(receiver, lobby, hx_swap_oob='true')


def _render_event(event: LobbyChanged, lobby: Lobby):
    if event.game != LITERALLYME or 'roster' in event.topics: return
    if event.topics & {'answer', 'vote', 'game'}:
        return notify_all(lobby, render_update, topics=event.topics)


lobby_events.subscribe(_render_event)
register_game_view(LITERALLYME, literallyme_view)
ws_url = lobby_ws('/literallyme')
register_game_page(LITERALLYME, 'Literally Me', lambda lobby_id: index.to(lobby_id=lobby_id))
