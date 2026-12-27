from collections.abc import Awaitable

from meme_games.core import *
from ..user import MemberName
from meme_games.domain import LobbyService, UserManager, notify_all
from .utils import register_route
from .spectators import Spectators, GameView

ws_rt = APIRouter('/ws')
register_route(ws_rt)

lobby_service = DI.get(LobbyService)
user_manager = DI.get(UserManager)


def lobby_view(r, lobby, conn_member):
    '''What every member sees when someone connects or drops: the spectator list and
    that member's connection state. The member who just connected also gets the board.'''
    common = Spectators(r, lobby, hx_swap_oob='true'), MemberName(r, conn_member)
    if r != conn_member: return common
    view = GameView(r, lobby, hx_swap_oob='true')
    parts = view if isinstance(view, tuple) else (view,)
    return (*parts, *common)


async def pong(sess) -> None:
    u = user_manager.get_or_create(sess)
    lobby = lobby_service.get_lobby(sess.get('lobby_id'))
    member = lobby.get_member(u.uid) if lobby else None
    if member and member.ws: await member.ws.send_json({'type': 'pong'})


def lobby_ws(path: str, recv: Callable = noop) -> str:
    '''Register a lobby websocket at `path` and return its url.'''
    async def on_recv(sess, data):
        if isinstance(data, dict) and data.get('type') == 'ping':
            await pong(sess)
            return
        result = recv(sess, data)
        if isinstance(result, Awaitable): await result

    ws_rt.ws(path, conn=ws_fn(), disconn=ws_fn(False))(on_recv)
    return f'{ws_rt.prefix}{path}'


def ws_fn(connected=True, render_fn: Callable = lobby_view):
    '''Returns a function that will be called when a user joins the lobby websocket'''
    async def user_joined(sess, send, ws):
        u = user_manager.get_or_create(sess)
        lobby = lobby_service.get_lobby(sess.get('lobby_id'))
        if not lobby: return
        if m := lobby.get_member(u.uid):
            if connected: m.connect(send, ws)
            elif not m.disconnect(ws): return

        else:
            if not connected: return  # user not found in the lobby and not connecting
            m = lobby.create_member(u, send=send, ws=ws)
            lobby_service.update(lobby)
        if connected: lobby_service.release_other_lobbies(u, lobby)

        await notify_all(lobby, render_fn, conn_member=m)

    return user_joined
