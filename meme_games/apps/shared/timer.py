from meme_games.core import *
from fasthtml import svg


def Timer(time: dt.timedelta | float = dt.timedelta(hours=1),
          total: dt.timedelta | float = 60,
          renderer: Any = Span,
          data_render: str = 'text', paused: bool = False) -> FT:
    if isinstance(time, dt.timedelta):
        time = time.total_seconds()
    if isinstance(total, dt.timedelta):
        total = total.total_seconds()

    return Div(
        renderer(data_duration=total * 1000,
                 data_remaining=time * 1000,
                 timer_text=True, timer=None if paused else True,
                 data_render=data_render, data_paused=str(paused).lower(),
                 _=None if paused else 'init immediately set @data-target to (Date.now()+@data-remaining as Number) as Date'),
        _='init renderTextTimers()', cls='mg-timer', data_ui='timer')


def DigitalDigit(value: str) -> FT:
    segments = ('abcdef', 'bc', 'abdeg', 'abcdg', 'bcfg', 'acdfg', 'acdefg', 'abc', 'abcdefg', 'abcdfg')
    polygons = (
        '8,2 40,2 34,10 14,10',
        '41,4 40,35 34,39 33,33 35,12',
        '39,42 36,73 29,65 32,47',
        '5,76 35,76 28,68 12,68',
        '3,73 5,42 11,47 10,65',
        '6,4 13,12 12,33 6,39 4,35',
        '8,39 14,35 32,35 37,40 31,44 13,44',
    )
    if value == ':':
        return svg.Svg(svg.Circle(cx=5, cy=27, r=3), svg.Circle(cx=5, cy=55, r=3),
                       viewBox='0 0 10 80', cls='mg-digital-colon', aria_hidden='true')

    return svg.Svg(
        *[svg.Polygon(points=points, data_segment=segment,
                      data_lit=str(segment in segments[int(value)]).lower())
          for segment, points in zip('abcdefg', polygons)],
        viewBox='0 0 44 80', cls='mg-digital-digit', data_digit=value, aria_hidden='true')


def DigitalTimer(seconds: float, paused: bool) -> FT:
    ticks = max(0, math.ceil(seconds * 100))
    digits = f'{ticks // 6000:02d}:{ticks // 100 % 60:02d}:{ticks % 100:02d}'
    status = 'Paused' if paused else 'Time up' if seconds <= 0 else 'Urgent' if seconds <= 10 else 'Active'
    return Div(
        Div(Span('活動限界まで', lang='ja'), Span('Active time remaining'), cls='mg-digital-heading'),
        Div(
            Div(*[DigitalDigit(value) for value in digits], cls='mg-digital-digits'),
            Div(Span('内部', lang='ja'), Span('Internal', cls='mg-digital-internal'),
                Span('Round timer', cls='mg-digital-system'),
                Span(status, cls='mg-digital-status'), cls='mg-digital-source'),
            cls='mg-digital-readout'),
        Div(Span('Standby'), Span('Normal'), Span('Urgent'), cls='mg-digital-modes'),
        cls='mg-timer-digital', aria_hidden='true')


def ArtTimer(seconds: float, paused: bool) -> FT:
    status = 'Paused' if paused else 'Time up' if seconds <= 0 else 'Time remaining'
    return Div(
        Div(cls='mg-art-heading'),
        Div(Span(f'{max(0, math.ceil(seconds))}s', data_theme_time=True), cls='mg-art-readout'),
        Div(Div(cls='mg-art-progress'), cls='mg-art-track'),
        Div(Span(status, data_theme_status=True), cls='mg-art-caption'),
        cls='mg-timer-art', aria_hidden='true')


def CircleTimer(time: dt.timedelta | float, **kwargs: Any) -> FT:
    seconds = time.total_seconds() if isinstance(time, dt.timedelta) else time
    circumference = 2 * math.pi * 45
    total = kwargs.get('total', 60)
    duration = total.total_seconds() if isinstance(total, dt.timedelta) else total
    ratio = min(1, max(0, seconds) / duration) if duration > 0 else 0
    paused = kwargs.get('paused', False)
    renderer = Div(
        svg.Svg(
            svg.Circle(cx=50, cy=50, r=45, stroke='currentColor', stroke_width=10,
                       fill='none', cls='text-gray-300'),
            svg.Circle(cx=50, cy=50, r=45, stroke='currentColor', stroke_width=10,
                       fill='none', cls='text-green-500', ring_fg=True,
                       stroke_dasharray=f'{circumference:.3f}',
                       stroke_dashoffset=f'{circumference * (1 - ratio):.3f}'),
            svg.Text(f'{max(0, math.ceil(seconds))}s', x='50%', y='50%', text_anchor='middle',
                     timer_text=True, dominant_baseline='middle', cls='fill-current'),
            viewBox='0 0 100 100', cls='mg-timer-circle w-20 h-20', aria_hidden='true'),
        DigitalTimer(seconds, paused),
        ArtTimer(seconds, paused),
        cls='mg-visual-timer', role='timer', aria_label=f'{max(0, math.ceil(seconds))} seconds remaining',
        style=f'--mg-timer-remaining: {ratio:.6f}', data_urgent=str(seconds <= 10).lower())
    return Timer(time, renderer=renderer, data_render='circle', **kwargs)
