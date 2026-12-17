"""A ranked score and chat rail alongside the current round."""

from collections.abc import Callable

from meme_games.core import Button, ButtonT, Card, Div, FT, H2, P, Span, TextT
from meme_games.domain import Lobby, LobbyMember, User, is_player
from ..user import UserInfo
from .general import PlayerRail, RosterCard, classes


def players(lobby: Lobby) -> list[LobbyMember]:
    return [member for member in lobby.sorted_members() if member.is_player]


def winners(lobby: Lobby) -> list[LobbyMember]:
    """Only a positive score on the last reveal wins. Ties share the win."""
    if not lobby.state.finished: return []
    totals = lobby.state.totals()
    seated = players(lobby)
    top = max((totals.get(member.uid, 0) for member in seated), default=0)
    if not top: return []
    return sorted((member for member in seated if totals.get(member.uid) == top),
                  key=lambda member: member.name)


def outcome(lobby: Lobby) -> str:
    if not lobby.state.finished: return ''
    names = [member.name for member in winners(lobby)]
    if not names: return 'Nobody scored'
    if len(names) == 1: return f'{names[0]} wins!'
    return f'{", ".join(names[:-1])} and {names[-1]} tie!'


def Result(lobby: Lobby) -> FT | None:
    title = outcome(lobby)
    if not title: return None
    result_id = f'{lobby.current_game}-result'
    return Card(H2(title, id=f'{result_id}-title', cls='m-0'),
                P('The host can start a new game.', cls=(TextT.muted, 'm-0')),
                id=result_id, cls='mg-panel text-center', body_cls='space-y-2 p-5',
                data_ui=result_id)


def Scoreboard(receiver: LobbyMember | User, lobby: Lobby, play: Callable, prefix: str) -> FT:
    game, state = lobby.current_game, lobby.state
    totals = state.totals()
    seated = sorted(players(lobby), key=lambda member: (-totals.get(member.uid, 0), member.name))
    winning = {member.uid for member in winners(lobby)}
    rows = [Div(UserInfo(receiver, member.user, member.is_connected, member.is_host,
                         avatar_cls='h-12 w-12'),
                Span(totals.get(member.uid, 0), id=f'{prefix}-total-{member.uid}',
                     cls='tabular-nums font-semibold', data_ui=f'{prefix}-total'),
                cls='flex items-center justify-between gap-2',
                data_ui=f'{game}-score-row', data_uid=member.uid,
                data_points=str(totals.get(member.uid, 0)),
                data_winner='true' if member.uid in winning else None)
            for member in seated]
    waiting = state.phase.value == 'waiting'
    join = Button('Join', hx_post=play, hx_swap='none', cls=(ButtonT.default, 'w-full'),
                  data_ui=f'{game}-join') if waiting and not is_player(receiver) and not lobby.locked else None

    return RosterCard('Players' if waiting else 'Scores', rows, join,
                      id=f'{game}-scoreboard', data_ui=f'{game}-scoreboard')


def ScoreGame(receiver: LobbyMember | User, lobby: Lobby, *stage, play: Callable, prefix: str = '', **kwargs) -> FT:
    game = lobby.current_game
    prefix = prefix or game
    return Div(
        PlayerRail(receiver, lobby, Scoreboard(receiver, lobby, play, prefix), cls=f'mg-{prefix}-rail'),
        Div(*stage, cls=f'mg-{prefix}-stage min-w-0 flex w-full flex-col gap-4 [overflow-wrap:anywhere]'),
        id='game',
        cls=classes(f'mg-game mg-player-layout mg-game-{game} mg-score-game',
                    'grid min-w-0 items-start gap-6 lg:grid-cols-[20rem_minmax(0,1fr)]',
                    kwargs.pop('cls', '')),
        data_ui='game', data_game=game, data_phase=lobby.state.phase.value, **kwargs)
