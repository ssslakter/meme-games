import asyncio

import fasthtml.common as fh

from .utils import *
from meme_games.core import *
from meme_games.domain import *
from meme_games.apps.user import *
from .general import *
from .rules import game_rules


__all__ = ['Settings', 'SettingsPanel', 'LobbyTools', 'Section', 'GameRules',
           'lock_lobby', 'toggle_agents', 'switch_game', 'SwitchGame', 'GoTo', 'SettingsPopup']


rt = APIRouter()
register_route(rt)

lobby_service = DI.get(LobbyService)


def Setting(icon: str, title: str = None, hx_swap='none',
            cls=('uk-btn cursor-pointer', ButtonT.default, 'w-full justify-start px-3 py-2'), **kwargs):
    return DivLAligned(
        UkIcon(icon, width=20, height=20),
        Span(title, cls="pl-2"),
        cls=cls,
        hx_swap=hx_swap,
        **kwargs
    )


def LockLobby(l: Lobby, cls=('uk-btn cursor-pointer', ButtonT.default, 'w-full justify-start px-3 py-2')):
    args = ('lock-open', 'Lock lobby') if not l.locked else ('lock', 'Unlock lobby')
    return Setting(*args, hx_post=lock_lobby, cls=cls)(hx_swap_oob='outerHTML', id='lock-lobby')


def MonitorVisibility(lobby: Lobby):
    return Div(
        CheckboxX(id='hide-from-monitor', name='hidden_from_monitor', value='1',
                  checked=lobby.hidden_from_monitor, cls='shrink-0',
                  hx_post=set_monitor_visibility.to(lobby_id=lobby.id), hx_trigger='change',
                  hx_target='#monitor-visibility', hx_swap='outerHTML', hx_disabled_elt='this',
                  _='on htmx:afterRequest if not event.detail.successful set my checked to my defaultChecked'),
        FormLabel('Hide lobby from Monitor', fr='hide-from-monitor', cls='m-0 cursor-pointer'),
        id='monitor-visibility', cls='mg-settings-check flex items-center gap-2')


def AllowAgents(lobby: Lobby, save_preference=False):
    # MonsterUI's Input also carries `uk-input`, which sizes it like a text field and
    # squashes the box into a pill; CheckboxX is the plain `uk-checkbox` input.
    return Div(
        Div(
            CheckboxX(id='allow-agents-checkbox', checked=lobby.allow_agents,
                      cls='shrink-0', hx_post=toggle_agents, hx_trigger='change',
                      hx_target='#allow-agents', hx_swap='outerHTML'),
            FormLabel('Allow agents to join', fr='allow-agents-checkbox', cls='m-0 cursor-pointer'),
            cls='mg-settings-check flex items-center gap-2'),
        Script(f"localStorage.setItem('meme-games.allow-agents', '{str(lobby.allow_agents).lower()}')")
            if save_preference else None,
        id='allow-agents', data_ui='allow-agents')

def GoTo(url: str):
    '''Sends a websocket-connected member to `url` - used when the host changes the game.'''
    # htmx reads a selector-form OOB element as a template and inserts only its children,
    # so the childless carrier used to arrive as nothing at all and never navigated
    return Div(Div(_=f'init go to url "{url}"'), hx_swap_oob='beforeend:body')


def Section(title: str, *content, open=False, **kwargs):
    '''A collapsible group inside the settings panel.'''
    return Details(
        Summary(UkIcon('chevron-right', width=16, height=16, cls='mg-section-caret shrink-0'), title,
                cls='mg-settings-section-title'),
        Div(*content, cls='mg-settings-section-body'),
        open=open, cls='mg-settings-section-group', **kwargs)


def TransferHost(lobby: Lobby):
    '''Host-only: pick another member and give them the host seat.'''
    others = [m for m in lobby.sorted_members() if not m.is_host]
    if not others: return None
    return Form(
        fh.Select(
            fh.Option('Transfer host to…', value='', disabled=True, selected=True),
            *[fh.Option(m.name, value=m.uid) for m in others],
            name='uid', required=True, cls='uk-select min-w-0 flex-1'),
        Button('Transfer', cls=(ButtonT.default, 'shrink-0'), type='submit'),
        hx_post=transfer_host, hx_swap='none',
        cls='flex items-center gap-2', data_ui='transfer-host')


def SettingsPopup(title: str, panel_id: str, *content: FT, **kwargs: Any) -> FT:
    return Div(
        Button(Span(title), UkIcon('chevron-right', width=16, height=16),
               type='button', popovertarget=panel_id, cls=(ButtonT.default, 'w-full justify-between')),
        Div(Div(H4(title), Button(UkIcon('x'), type='button', aria_label='Close',
                                 popovertarget=panel_id, popovertargetaction='hide', cls=ButtonT.ghost),
                cls='flex items-center justify-between'),
            *content, id=panel_id, popover='auto', aria_label=title, cls='mg-settings-popup mg-panel'),
        **kwargs)


def SwitchGame(lobby: Lobby):
    '''Host-only: moves the whole lobby to another game, keeping everyone in it.'''
    others = [(game, name) for game, (name, _) in GAME_PAGES.items() if game != lobby.current_game]
    if not others: return None
    return SettingsPopup(
        'Switch game', 'switch-game-options',
        Div(*[Button(name, cls=(ButtonT.default, 'w-full'),
                     hx_post=switch_game.to(game=game), hx_swap='none')
              for game, name in others], cls='grid grid-cols-2 gap-2'),
        data_ui='switch-game')


def Settings(*lobby_settings, lobby: Lobby = None, member: LobbyMember = None):
    lobby_settings = tuple(lobby_settings or ())
    if lobby and is_host(member):
        lobby_settings += (MonitorVisibility(lobby), AllowAgents(lobby), TransferHost(lobby), SwitchGame(lobby))
    if not any(lobby_settings): return None
    return Div(*lobby_settings, cls='mg-lobby-settings', data_ui='lobby-settings')


def SettingsPanel(*lobby_settings, lobby: Lobby = None, member: LobbyMember = None):
    settings = Settings(*lobby_settings, lobby=lobby, member=member)
    if settings is None: return None
    return Details(
        Summary(UkIcon('cog', width=18, height=18, cls='shrink-0'), 'Game settings',
                cls='mg-settings-summary'),
        settings,
        open=True, cls='mg-settings-panel w-full rounded-lg border bg-card shadow-sm',
        data_ui='settings-panel')


def GameRules(lobby: Lobby):
    '''The rules of whatever the lobby is playing, the same text the agents are given.'''
    rules = game_rules(lobby.current_game)
    if not rules: return None
    return Div(
        Button(UkIcon('book-open', cls='mr-2', width=20, height=20), 'Rules',
               cls=(ButtonT.default, 'inline-flex w-full items-center justify-center whitespace-nowrap px-4 py-2'),
               data_uk_toggle='target: #game-rules'),
        Modal(Div(render_md(rules), cls='mg-rules-body'),
              header=ModalTitle('How to play'), id='game-rules', data_ui='game-rules'))


def LobbyTools(reciever: LobbyMember | User, lobby: Lobby, *lobby_settings: Any,
               cls: Any = (), show_chat: bool = True, extra: FT | None = None) -> FT:
    from .spectators import Spectators
    from .chat import ChatPanel
    return GameRail(
        Div(
            # Rules sit above the settings: an open host panel is taller than a laptop
            # screen, and the page under it does not always scroll the button into view.
            GameRules(lobby),
            SettingsPanel(*lobby_settings, lobby=lobby, member=reciever),
            Button(UkIcon('log-out', cls='mr-2', width=20, height=20), 'Leave lobby',
                   cls=(ButtonT.destructive, 'inline-flex w-full items-center justify-center whitespace-nowrap px-4 py-2'),
                   hx_post=leave_lobby, hx_swap='none', data_ui='leave-lobby'),
            cls='mg-lobby-tools-head w-full min-h-0 space-y-3'),
        Div(ChatPanel(reciever, lobby) if show_chat else extra, Spectators(reciever, lobby),
            cls='mg-lobby-talk flex w-full min-h-0 flex-1 flex-col gap-3'),
        cls=('mg-lobby-tools justify-between', cls),
        data_ui='lobby-tools')


#-----------------------------------#
#------------- Routes --------------#
#-----------------------------------#

@rt('/switch_game', methods=['post'])
async def switch_game(req: Request, game: str):
    lobby, _, p = lobby_state(req)
    if not is_host(p): return add_toast(req.session, "Only the host can switch the game", "error")
    url = game_url(game, lobby.id)
    if not url: return add_toast(req.session, "Unknown game", "error")
    if timer := getattr(lobby.state, 'timer', None): timer.stop()
    # A private deal is invalid once switching games unseats its players.
    if getattr(lobby.state, 'reset_on_switch', False): lobby.state.restart()
    for member in lobby.members.values(): member.spectate()
    lobby.unlock()
    lobby.play_game(game)
    lobby_service.update(lobby)
    # everyone in the lobby follows the host into the new game
    def update(*_): return GoTo(url)
    await notify_all(lobby, update, but=p)
    return Redirect(url)


@rt('/lock', methods=['post'])
async def lock_lobby(req: Request):
    lobby: Lobby = req.state.lobby
    p = lobby.get_member(req.state.user.uid)
    if not is_host(p): return
    if lobby.locked: lobby.unlock()
    else: lobby.lock()
    lobby_service.update(lobby)
    def update(*_): return LockLobby(lobby)
    return await notify(p, update)


@rt
async def transfer_host(req: Request, uid: str = ''):
    lobby, _, member = lobby_state(req)
    if not is_host(member): return add_toast(req.session, 'Only the host can transfer the host', 'error')
    if not lobby.transfer_host(uid): return add_toast(req.session, 'Pick someone in the lobby', 'error')
    lobby_service.update(lobby)
    url = game_url(lobby.current_game, lobby.id)
    if not url: return add_toast(req.session, 'Cannot open this lobby', 'error')
    await notify_all(lobby, lambda *_: GoTo(url), but=member)
    return Redirect(url)


@rt('/lobby/visibility', methods=['post'])
async def set_monitor_visibility(req: Request, lobby_id: str, hidden_from_monitor: bool = False):
    lobby, _, member = lobby_state(req)
    if lobby.id != lobby_id: raise HTTPException(409, 'Refresh the lobby before changing visibility.')
    if not is_host(member): raise HTTPException(403, 'Only the host can change lobby visibility.')
    lobby.hidden_from_monitor = hidden_from_monitor
    lobby_service.update(lobby)
    return MonitorVisibility(lobby)


@rt('/agents', methods=['post'])
async def toggle_agents(req: Request):
    lobby: Lobby = req.state.lobby
    member = lobby.get_member(req.state.user.uid)
    if not is_host(member): return
    lobby.allow_agents = not lobby.allow_agents
    lobby_service.update(lobby)
    return AllowAgents(lobby, save_preference=True)


async def _announce_release(lobby: Lobby, uid: str, abandoned: bool) -> None:
    await notify_all(lobby, lambda *_: UserRemover(uid))
    await lobby_events.publish(lobby, *(('roster', 'game') if abandoned else ('roster',)))


def _on_released(lobby: Lobby, uid: str, abandoned: bool) -> None:
    try: loop = asyncio.get_running_loop()
    except RuntimeError: return
    loop.create_task(_announce_release(lobby, uid, abandoned))


lobby_service.on_released = _on_released


@rt
async def leave_lobby(req: Request):
    lobby: Lobby = req.state.lobby
    uid = req.state.user.uid
    if not lobby: return
    if lobby.locked: return add_toast(req.session, 'The game is still going', 'error')
    # None means the last person left and the lobby is already gone
    abandoned = lobby_service.leave(lobby, uid)
    if abandoned is not None:
        await notify_all(lobby, lambda *_: UserRemover(uid))
        # always a roster event: someone leaving can hand the host seat to whoever is left,
        # and the controls that come with it have to appear without a reload
        await lobby_events.publish(lobby, *(('roster', 'game') if abandoned else ('roster',)))
    return Redirect('/')
