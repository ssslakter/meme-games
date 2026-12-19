from collections.abc import Callable

import fasthtml.common as fh

from meme_games.core import *


def classes(*parts) -> str:
    '''Flatten class groups into one string.

    `stringify` joins with `str()`, so a nested group comes out as its Python repr:
    passing `cls=('mg-lobby-tools', cls)` on to a helper that stringifies again wrote
    `('mg-lobby-tools justify-between', ())` into the class attribute, and the hook
    every theme targets never existed. Empty groups leave a literal `()` the same way.
    '''
    out = []
    for p in parts:
        if not p: continue
        out.append(classes(*p) if isinstance(p, (list, tuple)) else str(p))
    return ' '.join(x for x in out if x)


def Panel(*c, cls=(), rounded='lg', **kwargs) -> FT:
    '''Generic panel component. Use for divs with background color.'''
    cls = classes('mg-panel', cls, f'rounded-{rounded}')
    return Div(*c, cls=cls, data_ui='panel', **kwargs)


def GameArt(game: str, cls: str = '') -> FT:
    return Img(src=f'/static/images/{game}.svg', alt='', width=300, height=216,
               cls=classes('mg-game-art', cls))


def DialogClose() -> FT:
    return fh.Button(type='button', aria_label='Close', data_uk_close=True,
                     cls='uk-modal-close mg-dialog-close')


def WaitingCard(game: str, title: str, status: str, start: Callable | None, *,
                ready: bool, include: str | None = None, **kwargs: Any) -> FT:
    action = Button('Start game', hx_post=start, hx_swap='none', hx_include=include,
                    disabled=not ready, cls=(ButtonT.primary, 'w-full max-w-xs'),
                    data_ui=f'{game}-start') if start else None
    if ready and not start:
        action = P('Waiting for the host', cls=TextT.muted)

    return Card(GameArt(game), H3(title), P(status, cls=TextT.muted, role='status'), action,
                cls='mg-game-controls text-center', body_cls='space-y-4 p-6', **kwargs)


def GameRail(*content, cls=(), data_ui='game-rail', **kwargs):
    return Div(
        *content,
        cls=classes('mg-game-rail flex min-h-[calc(100vh-7rem)] min-w-0 flex-col gap-4', cls),
        data_ui=data_ui,
        **kwargs,
    )


def PlayerRail(receiver: Any, lobby: Any, roster: FT, cls: str = '', **kwargs: Any) -> FT:
    from .chat import ChatPanel

    return GameRail(roster, ChatPanel(receiver, lobby),
                    cls=classes('mg-player-rail lg:max-h-[calc(100vh-7rem)] lg:overflow-hidden', cls), **kwargs)


def RosterCard(title: str, rows: list[FT], join: FT | None, **kwargs: Any) -> FT:
    return Card(
        Div(H4(title, cls='mg-team-name'), Span(len(rows), cls='text-sm tabular-nums'),
            cls='flex items-center justify-between'),
        *rows, join,
        cls='mg-game-card mg-team-card min-w-0', body_cls='space-y-3 p-4', **kwargs)


def GameShell(main, tools, cls=(), **kwargs):
    return Div(
        main,
        tools,
        cls=classes('mg-game-shell grid w-full items-start gap-6 xl:grid-cols-[minmax(0,1fr)_23rem]', cls),
        data_ui='game-shell',
        **kwargs,
    )

def Background(no_image: bool = False):
    bg_cls = '' if no_image else "bg-[url('/static/images/background.jpg')]"
    return Div(
        Div(cls="absolute inset-0 backdrop-blur-sm dark:bg-black/30"),
        cls=f"mg-background fixed inset-0 z-[-1] bg-cover bg-center bg-fixed filter {bg_cls}",
        data_ui='background',
        id='background',
        hx_swap_oob='true'
    )

def ColoredPoints(value: int):
    v_txt = '+' + str(value) if value >0 else value
    sign = 'positive' if value > 0 else 'negative' if value < 0 else 'neutral'
    return Span(v_txt, data_ui='score-change', data_sign=sign, cls=f"""mg-score {'bg-red-100 dark:bg-red-500' if value < 0
                                else 'bg-green-100 dark:bg-green-500' if value > 0 
                                else 'bg-gray-200 dark:bg-gray-700'} px-2 py-0.5 rounded""")
