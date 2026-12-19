from meme_games.core import *
from meme_games.domain import Lobby, LobbyService, BASIC_GAME
from ..shared import *

lobby_service = DI.get(LobbyService)


def elapsed_text(started_at: dt.datetime) -> str:
    seconds = max(0, int((dt.datetime.now() - started_at).total_seconds()))
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f'{hours}h {minutes:02d}m {seconds:02d}s' if hours else f'{minutes}m {seconds:02d}s'


def LobbyInfo(lobby: Lobby) -> FT:
    playing = lobby.current_game != BASIC_GAME and lobby.game_started_at is not None
    game_name = GAME_PAGES[lobby.current_game][0] if lobby.current_game in GAME_PAGES else lobby.current_game.title()
    players = [member for member in lobby.sorted_members() if member.is_player]
    count = f'{len(players)} player' if len(players) == 1 else f'{len(players)} players'
    duration = (Span(elapsed_text(lobby.game_started_at), data_elapsed=lobby.game_started_at.astimezone().isoformat(),
                     cls='mg-monitor-duration') if playing
                else Span('In lobby', cls='mg-monitor-duration'))
    return Article(
        Div(
            H3(lobby.id, cls='mg-monitor-lobby-title'),
            Span(count, cls='mg-monitor-members', data_ui='monitor-player-count'),
            cls='flex items-center justify-between gap-3'),
        Ul(*[Li(member.name, data_ui='monitor-player') for member in players],
           cls='mg-monitor-players') if players else None,
        Div(
            Span('Game', cls='mg-monitor-label'),
            Span(game_name, cls='mg-monitor-game'),
            cls='mg-monitor-detail'),
        Div(
            Span('Playing for' if playing else 'Status', cls='mg-monitor-label'),
            duration,
            cls='mg-monitor-detail'),
        A('Open lobby', href=game_url(lobby.current_game, lobby.id) or '/', hx_boost='false',
          cls=(ButtonT.primary, 'uk-btn')),
        cls='mg-monitor-lobby', data_ui='monitor-lobby')


@settings_rt
def monitor() -> FT:
    lobbies = sorted((lobby for lobby in lobby_service.lobbies.values() if not lobby.hidden_from_monitor),
                     key=lambda lobby: lobby.game_started_at or dt.datetime.min, reverse=True)
    return LobbyPage(
        Main(
            H1('Lobby monitor', cls='mg-monitor-title'),
            P('Public lobbies and the games currently in progress.', cls='mg-monitor-description'),
            Div(*[LobbyInfo(lobby) for lobby in lobbies], cls='mg-monitor-list') if lobbies
            else P('No public lobbies.', cls='mg-monitor-empty'),
            _='init renderElapsedTimers()',
            cls='mg-monitor'),
        no_image=True,
        page='monitor')
