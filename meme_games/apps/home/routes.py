from meme_games.core import *
from meme_games.domain import *
from ..shared.utils import *
from ..shared.navigation import *
from ..shared import settings_rt as rt


logger = logging.getLogger(__name__)

GAME_BLURBS = {
    "Alias": "Guess the words before time runs out!",
    "Codenames": "Give clever clues to find your team's words.",
    "Who Am I": "Ask yes/no questions to guess your identity.",
    "Hive Mind": "Write the obvious answer. Matching the room is the whole point.",
    "Literally Me": "Imitate your friends and spot their real answers.",
    "Wrong Chat": "One player got a different question. Can you spot them by their reply?",
}


def GameCard(game: str, title: str, desc: str, href: str) -> FT:
    return A(
        GameArt(game),
        H2(title, cls="text-xl font-semibold mb-2 text-[color:hsl(var(--card-foreground))]"),
        P(desc, cls="text-sm text-[color:hsl(var(--muted-foreground))]"),
        href=href, hx_boost='false', data_new_lobby='true',
        cls=(
            "mg-game-card mg-game-link flex flex-col items-center text-center p-6 rounded-xl shadow hover:shadow-lg transition "
            "bg-[color:hsl(var(--card))] "
            "border border-[color:hsl(var(--border))]"
        ), data_ui='game-card'
    )



@rt
def index() -> Any:
    games = {name: (game, url) for game, (name, url) in GAME_PAGES.items()}
    footer = Footer(Div(
                P("© 2025 Meme games. All rights reserved.",
                  cls="text-[color:hsl(var(--muted-foreground))]"),
                Div(
                    DivHStacked(
                        UkIcon("github"),
                        A("Repo",href="https://github.com/ssslakter/meme-games", cls="hover:underline",), cls=""),
                    cls="flex space-x-4 mt-4 sm:mt-0 text-[color:hsl(var(--muted-foreground))]"
                ),
                cls="max-w-5xl mx-auto px-4 py-8 flex flex-col sm:flex-row justify-between items-center text-sm"
            ),
             cls="bg-[color:hsl(var(--card))] border-t border-[color:hsl(var(--border))] mt-12"
        )
    return (Title("Home"),
            Div(
        Background(no_image=True),
        Main(
            Navbar(),
            Section(
                H1(
                    "Welcome to Meme games",
                    cls="text-4xl font-bold mb-6 text-center text-[color:hsl(var(--foreground))]"
                ),
                P(
                    "Play fun party games with friends — all in one place.",
                    cls="text-lg mb-6 text-center text-[color:hsl(var(--muted-foreground))]"
                ),
                Div(
                    CheckboxX(id='hide-new-lobby', cls='shrink-0'),
                    FormLabel('Hide new lobby from Monitor', fr='hide-new-lobby', cls='m-0 cursor-pointer'),
                    cls='mg-settings-check flex items-center justify-center gap-2 mb-6'
                ),
                Div(
                    *[GameCard(games[name][0], name, desc, page_url(games[name][1]))
                      for name, desc in GAME_BLURBS.items() if name in games],
                    cls="mg-game-cards flex flex-wrap justify-center gap-6"
                ),
                cls=(
                    "max-w-5xl mx-auto px-4 py-12"
                )
            ),
            # Section(
            #     H2(
            #         "Ready to Play?",
            #         cls="text-2xl font-bold mb-4 text-gray-900 dark:text-gray-100"
            #     ),
            #     P(
            #         "Create a lobby, invite your friends, and start having fun in seconds.",
            #         cls="mb-6 text-gray-700 dark:text-gray-300"
            #     ),
            #     A(
            #         "Create Lobby",
            #         href="/create-lobby",
            #         cls="inline-block px-6 py-3 bg-blue-600 text-white rounded-lg shadow hover:bg-blue-700 transition"
            #     ),
            #     cls="bg-white dark:bg-gray-900 border-t border-gray-200 dark:border-gray-700 py-8 mt-12 text-center"
            # ),
            cls="mg-page-content flex-1", data_ui='page-content'
        ),
        footer,
        cls="mg-page relative isolate flex flex-col min-h-screen pt-20 bg-gray-50 dark:bg-transparent",
        data_page='home', data_ui='page'
    ))
