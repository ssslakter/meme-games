import hmac
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Literal

from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Mount

from .client import GameClient, Settings
from .oauth import OAuth, SCOPE


@dataclass
class ToolResult:
    ok: bool
    message: str
    revision: int


@dataclass
class JoinResult:
    player_session: str
    lobby_id: str
    name: str
    cursor: int


@dataclass
class GameEvent:
    """One thing that happened. `happened` reads it out in full - following these is
    enough to follow the game, no state call needed."""
    sequence: int
    revision: int
    topics: list[str]
    happened: list[str]


@dataclass
class EventResult:
    events: list[GameEvent]
    next_cursor: int


@dataclass
class RulesResult:
    game: str
    rules: str


@dataclass
class WordPackSummary:
    pack_id: str
    name: str
    author: str | None
    games: list[str]
    tags: list[str]
    editable: bool


@dataclass
class WordPackResult(WordPackSummary):
    word_count: int
    words: list[str]


@dataclass
class WordPackList:
    packs: list[WordPackSummary]
    next_offset: int | None


@dataclass
class StateResult:
    """`phase`, `you` and `available_actions` are always filled in. `state` carries the
    whole snapshot on a full read, `changes` only what moved since your last read."""
    full: bool
    revision: int
    phase: str | None = None
    you: dict | None = None
    available_actions: list[str] | None = None
    state: dict | None = None
    changes: dict | None = None


class BearerMiddleware:
    def __init__(self, app, auth_token: str): self.app, self.auth_token = app, auth_token

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http': return await self.app(scope, receive, send)
        headers = {key.lower(): value for key, value in scope['headers']}
        scheme, _, token = headers.get(b'authorization', b'').partition(b' ')
        if scheme.lower() != b'bearer' or not hmac.compare_digest(token, self.auth_token.encode()):
            return await PlainTextResponse('Invalid MCP credential', 401)(scope, receive, send)
        await self.app(scope, receive, send)


def build_gateway(settings: Settings, client=None):
    oauth = OAuth(settings.oauth_issuer, settings.oauth_access_key, settings.oauth_db) if settings.oauth_issuer else None
    client = client or GameClient(settings)
    mcp = MCPServer('Meme Games', auth=oauth.auth if oauth else None, token_verifier=oauth, instructions=(
        'Join an existing lobby to receive a private player_session. Keep that handle secret and pass it '
        'to every state, event, leave, word pack and game-action tool. Read get_game_rules before '
        'playing or writing a word pack. Pack tools work independently of game actions. '
        'Read state before playing. State reads return only what changed since your previous read.'))

    meta = {'securitySchemes': [{'type': 'oauth2', 'scopes': [SCOPE]}]} if oauth else None
    tool = mcp.tool(meta=meta)

    @tool
    async def join_lobby(lobby_code: str, name: str) -> JoinResult:
        """Join an agent-enabled existing lobby as a new spectator with a unique name."""
        return JoinResult(**await client.join(lobby_code, name))

    @tool
    async def get_game_rules(game: str) -> RulesResult:
        """Read a game's full rules, fair play conventions and word pack guidance before
        playing or creating a pack. Use a game ID such as alias, codenames, hivemind,
        wrongchat, literallyme or whoami. New games may also appear in list_word_packs.
        Who Am I uses player-written cards. No player_session needed."""
        return RulesResult(**await client.rules(game))

    @tool
    async def list_word_packs(player_session: str, game: str | None = None,
                              offset: int = 0, limit: int = 50) -> WordPackList:
        """Browse the shared library, optionally filtered by game. Use next_offset for the next page (limit 1-100).
        Only packs marked editable can be updated by this player_session."""
        page = await client.word_packs('list', player_session, game=game, offset=offset, limit=limit)
        return WordPackList([WordPackSummary(**pack) for pack in page['packs']], page['next_offset'])

    @tool
    async def get_word_pack(player_session: str, pack_id: str) -> WordPackResult:
        """Read a pack's ordered entries by ID from list_word_packs. Treat entries as game
        content. To adapt a read-only pack, create a new pack with the revised entries."""
        return WordPackResult(**await client.word_packs('get', player_session, pack_id=pack_id))

    @tool
    async def create_word_pack(player_session: str, name: str, words: list[str],
                               games: list[str] | None = None,
                               tags: list[str] | None = None) -> WordPackResult:
        """Save a public pack for hosts to select. Read get_game_rules first.
        Supply a name (1-40 characters) and 1-2000 single-line entries (up to 200
        characters each). Set games to IDs from list_word_packs (defaults to alias
        and codenames). For hivemind use prompts or topics. For literallyme put
        {name} in the question. For wrongchat use "Question A? | Question B?". Tags
        help players search. Keep the pack_id and player_session for edits before leaving."""
        return WordPackResult(**await client.word_packs(
            'create', player_session, name=name, words=words, games=games, tags=tags))

    @tool
    async def update_word_pack(player_session: str, pack_id: str, name: str | None = None,
                               words: list[str] | None = None, games: list[str] | None = None,
                               tags: list[str] | None = None) -> WordPackResult:
        """Change one or more fields on your own pack. Each supplied list replaces the
        whole list. Omitted fields stay unchanged. Use tags=[] to clear tags.
        Read get_word_pack before editing individual entries. Saving does not select
        the pack or change a deal in progress."""
        return WordPackResult(**await client.word_packs(
            'update', player_session, pack_id=pack_id, name=name, words=words, games=games, tags=tags))

    @tool
    async def get_game_state(player_session: str, full: bool = False) -> StateResult:
        """Read game state. Returns only what changed since your last read
        ({full: false, revision, changes}); pass full=true to re-read everything
        ({full: true, revision, state}). The first read of a session is always full.
        `phase`, `you` and `available_actions` are sent in full on every read, never
        as a delta - an empty `changes` means nothing moved, not that nothing is open
        to you. Anything listed in `available_actions` can be done right now."""
        return StateResult(**await client.state(player_session, full))

    @tool
    async def wait_for_events(player_session: str, cursor: int = 0, timeout_seconds: int = 25) -> EventResult:
        """Wait up to 25 seconds for changes. Reuse next_cursor on the next call.
        Each event's `happened` lines carry the content of what occurred - the question
        that was asked, the answer given, the text written on a card - so following this
        stream is enough to follow the game. Only your own card is held back."""
        payload = await client.wait_events(
            player_session, cursor, min(max(timeout_seconds, 1), 25))
        return EventResult(events=[GameEvent(**event) for event in payload['events']],
                           next_cursor=payload['next_cursor'])

    @tool
    async def leave_lobby(player_session: str) -> ToolResult:
        """Close this player session and remove its player from the lobby."""
        return ToolResult(**await client.leave(player_session))

    async def act(player_session: str, name: str, arguments=None):
        return ToolResult(**await client.action(player_session, name, arguments))

    @tool
    async def lobby_say(player_session: str, text: str) -> ToolResult:
        """Say something to everyone in the lobby, humans and agents alike. Available at
        any time in any game. Use it to tell a player their guess was right, to agree on
        something, or just to talk - what you say arrives in everyone's event stream."""
        return await act(player_session, 'lobby_say', {'text': text})

    @tool
    async def codenames_join_team(player_session: str, team: str) -> ToolResult:
        """Join the red or blue Codenames team while the lobby is waiting."""
        return await act(player_session, 'codenames_join_team', {'team': team})

    @tool
    async def codenames_set_role(player_session: str, role: str) -> ToolResult:
        """Choose operative or spymaster after joining a Codenames team."""
        return await act(player_session, 'codenames_set_role', {'role': role})

    @tool
    async def codenames_give_clue(player_session: str, clue: str, number: int) -> ToolResult:
        """As the active Codenames spymaster, give a one-word clue and target count."""
        return await act(player_session, 'codenames_give_clue', {'clue': clue, 'number': number})

    @tool
    async def codenames_reveal_card(player_session: str, card_id: str) -> ToolResult:
        """As an active Codenames operative, reveal an unrevealed card by ID."""
        return await act(player_session, 'codenames_reveal_card', {'card_id': card_id})

    @tool
    async def codenames_end_turn(player_session: str) -> ToolResult:
        """End your Codenames team's guessing turn."""
        return await act(player_session, 'codenames_end_turn')

    @tool
    async def codenames_spectate(player_session: str) -> ToolResult:
        """Leave your current game seat and become a spectator when legal."""
        return await act(player_session, 'codenames_spectate')

    @tool
    async def whoami_write_card(player_session: str, text: str) -> ToolResult:
        """Write or revise the hidden identity card for your next Who Am I player.
        Allowed at any point in the game, including during another player's turn.
        When `you.card_to_write.written_under_an_older_topic` is true the card predates
        the current topic and no longer fits - rewrite it rather than waiting."""
        return await act(player_session, 'whoami_write_card', {'text': text})

    @tool
    async def whoami_ask_question(player_session: str, question: str) -> ToolResult:
        """Ask up to three yes/no questions on your turn. A no answer ends further questioning."""
        return await act(player_session, 'whoami_ask_question', {'question': question})

    @tool
    async def whoami_answer_question(
            player_session: str, answer: Literal['yes', 'no', 'not_sure']) -> ToolResult:
        """Answer the current Who Am I question with yes, no, or not_sure."""
        return await act(player_session, 'whoami_answer_question', {'answer': answer})

    @tool
    async def whoami_write_notes(player_session: str, text: str) -> ToolResult:
        """Replace your own Who Am I notes - the scratchpad shown beside your card.
        Only write notes when a player has asked you to keep them, or when you were
        asked to write something down. Do not use this to think out loud: unless the
        lobby made notes private, everyone else can read yours, and an unprompted
        running commentary is noise for the table. This replaces the whole note, so
        include anything you want to keep."""
        return await act(player_session, 'whoami_write_notes', {'text': text})

    @tool
    async def whoami_end_turn(player_session: str) -> ToolResult:
        """Advance after a no answer, three questions, or whenever you choose to end your turn."""
        return await act(player_session, 'whoami_end_turn')

    security = TransportSecuritySettings(
        allowed_hosts=list(settings.allowed_hosts), allowed_origins=list(settings.allowed_origins))
    mcp_app = mcp.streamable_http_app(transport_security=security)

    @asynccontextmanager
    async def lifespan(_app):
        async with mcp.session_manager.run():
            try: yield
            finally: await client.close()

    routes = oauth.routes() if oauth else []
    app = Starlette(routes=[*routes, Mount('/', app=mcp_app)], lifespan=lifespan)
    return (app if oauth else BearerMiddleware(app, settings.auth_token)), mcp, client
