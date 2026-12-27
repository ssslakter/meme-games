from ..domain import GameState, ALIAS
from meme_games.domain import Lobby as _Lobby
from ...shared import *
from ...shared.spectators import register_game_view
from ...user import *
from .team import *
from .settings import *

Lobby = _Lobby[GameState]

def Game(reciever: LobbyMember | User, lobby: Lobby, **kwargs: Any) -> FT:
    state: GameState = lobby.state
    return Div(
        PlayerRail(reciever, lobby,
            Div(
                H3('Teams'),
                Div(*[TeamCard(reciever, team, state) for team in state.teams.values()],
                    NewTeamCard() if state.can_add_team() and not state.team_by_player(reciever) else None,
                    cls='mg-team-grid flex flex-col gap-3', data_ui='team-grid'),
                cls='mg-alias-team-content flex min-h-0 flex-col gap-4'),
            cls='mg-alias-teams',
            data_ui='alias-teams'),
        Div(WordPanel(reciever, state), GameControls(reciever, state),
            cls='mg-alias-stage flex min-w-0 items-start justify-center', data_ui='alias-stage'),
        id='game',
        cls=stringify(('mg-game mg-player-layout mg-game-alias grid min-w-0 items-start gap-6 lg:grid-cols-[20rem_minmax(0,1fr)]', kwargs.pop('cls', ''))),
        data_ui='game', data_game='alias', data_state=state.state,
        **kwargs
        )

def Page(reciever: LobbyMember | User, lobby: Lobby) -> Any:
    from ..routes import ws_url
    return (*LobbyPage(
        GameShell(
            Game(reciever, lobby),
            LobbyTools(reciever, lobby,
                       Div(HostGameActions(reciever, lobby.state), PackSelectButton(lobby.state),
                           ConfigLobby(reciever, lobby.state), cls='w-full space-y-3'),
                       show_chat=False)),
        hx_ext="ws",
        ws_connect=ws_url,
        no_image=True,
        user=reciever,
        title = f'Alias lobby: {lobby.id}',
        page='alias'
    ), PackSelectModal(lobby.state), RestartConfirmation())


def AliasView(reciever: LobbyMember | User, lobby: Lobby, **kwargs: Any):
    return (Game(reciever, lobby, **kwargs),
            HostGameActions(reciever, lobby.state),
            PackSelectButton(lobby.state, oob=True))


register_game_view(ALIAS, AliasView)
