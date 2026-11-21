from ...shared import *
from ...shared.settings import Setting
from ..domain import *
from meme_games.domain import Lobby, LobbyMember, User, is_host

Lobby = Lobby[WhoAmIState]


def PrivateNotesSetting(lobby: Lobby, editable: bool = True):
    from ..routes import toggle_private_notes
    private = lobby.state.config.private_notes
    args = ('eye-off', 'Notes: private') if private else ('eye', 'Notes: shared')
    cls = ('uk-btn', ButtonT.default, 'w-full justify-start px-3 py-2')
    post = dict(hx_post=toggle_private_notes) if editable else {}
    if not editable: cls = (*cls, 'opacity-60 pointer-events-none')
    return Setting(*args, cls=cls, **post)(hx_swap_oob='outerHTML', id='private-notes-setting')


def GameControl(lobby: Lobby, **kwargs):
    from ..routes import restart_game, start_game
    state = lobby.state
    button = (Button('Start game', hx_post=start_game, hx_swap='none', cls=(ButtonT.primary, 'w-full'))
              if state.phase == WhoAmIPhase.WAITING else
              Button('New game', hx_post=restart_game, hx_swap='none',
                     hx_confirm='Start a new game and clear cards and notes?',
                     cls=(ButtonT.destructive, 'w-full')))
    return Div(button, id='whoami-game-control', **kwargs)


def WhoAmISettings(reciever: LobbyMember | User, lobby: Lobby, **kwargs):
    from ..routes import update_topic
    editable = is_host(reciever)
    state = lobby.state
    topic = (dict(hx_post=update_topic, hx_trigger='input changed delay:300ms', hx_swap='none')
             if editable else {})
    return Div(
        GameControl(lobby) if editable else None,
        Div(FormLabel('Topic', fr='whoami-topic-input'),
            TextArea(state.config.topic, name='topic', id='whoami-topic-input', maxlength=TOPIC_MAX, rows=2,
                     placeholder='Everything', cls='uk-textarea w-full resize-y',
                     disabled=not editable, **topic),
            cls='space-y-1'),
        PrivateNotesSetting(lobby, editable),
        id='whoami-settings', cls='space-y-3', **kwargs)
