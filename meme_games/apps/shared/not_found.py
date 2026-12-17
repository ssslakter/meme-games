from meme_games.core import *
from .navigation import *

static_dir = Path(__file__).parent.parent / "static"

_LIVE2D = (
    '/static/scripts/imports/live2d/live2dcubismcore.min.js',
    '/static/scripts/imports/live2d/live2d.min.js',
    '/static/scripts/imports/live2d/pixi.min.js',
    '/static/scripts/imports/live2d/index.min.js',
)


def not_found(req: Request, exc):
    if req.method.lower() != "get":
        return Response("Not found", status_code=404)
    model_path = "/media/shizuku/shizuku.model.json"
    return (
        Title("Not Found"),
        *(Script(src=src) for src in _LIVE2D),
        LobbyPage(
            H1("404😭! Sorry, this page does not exist.", cls="mt-12 text-center text-white"),
            Div(cls="flex-1"),  # Spacer
            Div(
                Canvas(
                    id="canvas",
                    cls="aspect-1 max-h-[80vh] max-w-full mx-auto brightness-90 dark:brightness-50",
                    style="opacity: 0;",
                    _=f"""init call initLive2D(me, "{model_path}")
                                then wait 10ms then transition my opacity to 1 over 4000ms end""",
                ),
                cls="flex justify-center",
            ),
            hx_boost="true",
            cls="flex flex-col items-center h-screen",
            page='not-found',
        ),
    )
