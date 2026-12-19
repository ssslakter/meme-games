import asyncio
import hmac
import os

from meme_games.core import *
from meme_games.domain import *
from meme_games.apps.shared.actions import ActionRejected
from meme_games.apps.shared.agent import AgentGame, agent_games
from meme_games.apps.shared.chat import say_as
from meme_games.apps.shared.rules import GAMES_WITH_RULES, game_rules
from meme_games.apps.shared.utils import register_route
from meme_games.apps.word_packs.domain import PACK_GAMES, WordPack, WordPackRepo
from meme_games.apps.wrongchat.domain import WRONGCHAT, parse_pairs


rt = APIRouter('/internal/agents')
register_route(rt)

lobbies = DI.get(LobbyService)
users = DI.get(UserManager)
sessions = DI.get(AgentPlayerSessionService)
wordpacks = DI.get(WordPackRepo)
lobbies.on_forget.append(lambda lobby_id: _forget_lobby(lobby_id))


def _service_auth(req: Request):
    configured = os.environ.get('MCP_GATEWAY_SECRET', '')
    supplied = req.headers.get('x-meme-games-gateway', '')
    if not configured: raise HTTPException(404)
    if not hmac.compare_digest(configured, supplied): raise HTTPException(401, 'invalid_gateway_credential')


async def _body(req: Request) -> dict:
    _service_auth(req)
    try: data = await req.json()
    except ValueError: raise HTTPException(400, 'invalid_request')
    if not isinstance(data, dict): raise HTTPException(400, 'invalid_request')
    return data


def _name(value) -> str:
    name = ' '.join(str(value or '').split())
    if not 1 <= len(name) <= 40: raise HTTPException(422, 'invalid_name')
    return name


def _player(handle: str):
    session = sessions.get(str(handle or ''))
    if not session: raise HTTPException(401, 'invalid_player_session')
    lobby = lobbies.get_lobby(session.lobby_id)
    user = users.get(session.user_uid)
    member = lobby.get_member(session.user_uid) if lobby else None
    if not lobby or not user or not member: raise HTTPException(410, 'player_session_closed')
    return session, lobby, member


def _adapter(lobby: Lobby) -> AgentGame:
    adapter = agent_games.get(lobby.current_game)
    if not adapter: raise HTTPException(409, f'unsupported_game:{lobby.current_game}')
    return adapter


@rt('/join', methods=['post'])
async def join(req: Request):
    data = await _body(req)
    lobby = lobbies.get_lobby(str(data.get('lobby_code', '')))
    if not lobby: return JSONResponse({'detail': 'lobby_not_found'}, status_code=404)
    if not lobby.allow_agents: raise HTTPException(403, 'agents_disabled')
    if lobby.locked: raise HTTPException(409, 'lobby_locked')
    name = _name(data.get('name'))
    if any(member.name.casefold() == name.casefold() for member in lobby.members.values()):
        raise HTTPException(409, 'name_taken')
    session, handle = sessions.create(lobby.id, name)
    user = users.get(session.user_uid)
    member = lobby.create_member(user)
    lobbies.release_other_lobbies(user, lobby)
    adapter = agent_games.get(lobby.current_game)
    if adapter and not lobbies.elsewhere(user.uid, lobby.id): adapter.join(lobby, member)
    lobbies.update(lobby)
    await lobby_events.publish(lobby, 'roster')
    return {'player_session': handle, 'lobby_id': lobby.id, 'name': name, 'cursor': lobby.revision}


# last snapshot handed to each agent, keyed by the hash of its bearer handle
_LAST_SEEN_MAX = 200
_last_seen: dict[str, tuple[str, dict]] = {}

# What you may do right now is never a delta: an agent that read `changes: {}` had no
# way to tell "nothing moved" from "nothing is open to me", and sat waiting for a turn
# while it was free to rewrite a card the whole time.
ALWAYS_SENT = ('phase', 'you', 'available_actions')

# Chat belongs to the lobby, not to whichever game it is playing, so it is offered
# and answered here rather than in every game adapter.
LOBBY_ACTIONS = ('lobby_say',)


def _recall(session, lobby: Lobby, snapshot: dict, full: bool) -> dict | None:
    key = session.handle_hash
    stored = _last_seen.pop(key, None)
    _last_seen[key] = (lobby.id, snapshot)
    while len(_last_seen) > _LAST_SEEN_MAX:
        oldest = next(iter(_last_seen))
        if oldest == key: break
        _last_seen.pop(oldest)
    if full or not stored or stored[0] != lobby.id: return None
    previous = stored[1]
    if previous.get('game') != snapshot.get('game'): return None
    return previous


def _forget_lobby(lobby_id: str) -> None:
    for key, (seen_lobby, _) in list(_last_seen.items()):
        if seen_lobby == lobby_id: _last_seen.pop(key, None)


def _with_lobby_chat(snapshot: dict, lobby: Lobby) -> dict:
    snapshot['chat'] = [message.to_dict() for message in lobby.chat[-30:]]
    snapshot['available_actions'] = [*snapshot.get('available_actions', ()), *LOBBY_ACTIONS]
    return snapshot


@rt('/rules', methods=['post'])
async def rules(req: Request):
    data = await _body(req)
    game = str(data.get('game', ''))
    text = game_rules(game)
    if not text: return JSONResponse(
        {'detail': f'unknown_game:{game}', 'valid_games': GAMES_WITH_RULES}, status_code=404)
    return {'game': game, 'rules': text}


# Packs live in the shared library. Authoring needs a player identity but
# works even when the current game has no agent gameplay adapter.
async def _pack_request(req: Request):
    data = await _body(req)
    session, _, _ = _player(data.get('player_session'))
    return data, session.user_uid


def _pack_result(pack: WordPack, uid: str, *, include_words=True):
    author = pack.author or (users.get(pack.author_id) if pack.author_id else None)
    result = {'pack_id': pack.id, 'name': pack.name, 'games': pack.game_ids, 'tags': pack.tags,
              'author': author.name if author else None, 'editable': pack.author_id == uid}
    if include_words:
        words = pack.words
        result.update(words=words, word_count=len(words))
    return result


def _pack_by_id(data: dict):
    pack_id = data.get('pack_id')
    if not isinstance(pack_id, str) or not pack_id: raise HTTPException(422, 'invalid_pack_id')
    return wordpacks.get_by_id(pack_id)


def _line(value, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value.splitlines() != [value]:
        raise HTTPException(422, f'{field} must be a non-empty single line')
    return value.strip()


def _edit_pack(pack: WordPack, data: dict):
    if not {'name', 'words', 'games', 'tags'}.intersection(data):
        raise HTTPException(422, 'Provide name, words, games or tags')
    if 'name' in data: pack.name = ' '.join(_line(data['name'], 'name').split())
    if 'words' in data:
        words = data['words']
        if not isinstance(words, list) or not words:
            raise HTTPException(422, 'words must be a non-empty list')
        pack.words_ = '\n'.join(_line(word, 'Each entry') for word in words)
    if 'tags' in data:
        tags = data['tags']
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            raise HTTPException(422, 'tags must be a list of strings')
        pack.set_tags(tags)
    try:
        if 'games' in data:
            games = data['games']
            if not isinstance(games, list) or not games or not all(isinstance(g, str) for g in games):
                raise HTTPException(422, 'games must be a non-empty list of game IDs')
            pack.set_games(games)
        pack.validate_limits()
        if WRONGCHAT in pack.game_ids: parse_pairs(pack.words_)
    except ValueError as error: raise HTTPException(422, str(error))


@rt('/word_packs/list', methods=['post'])
async def list_word_packs(req: Request):
    data, uid = await _pack_request(req)
    offset, limit = data.get('offset', 0), data.get('limit', 50)
    if type(offset) is not int or not 0 <= offset < 2**63 or type(limit) is not int or not 1 <= limit <= 100:
        raise HTTPException(422, 'invalid_offset_or_limit')
    game = data.get('game', '')
    if not isinstance(game, str) or game and game not in PACK_GAMES:
        raise HTTPException(422, 'Unknown pack game')
    packs = wordpacks.get_all(offset=offset, limit=limit + 1, game=game, metadata_only=True)
    return {'packs': [_pack_result(pack, uid, include_words=False) for pack in packs[:limit]],
            'next_offset': offset + limit if len(packs) > limit else None}


@rt('/word_packs/get', methods=['post'])
async def get_word_pack(req: Request):
    data, uid = await _pack_request(req)
    pack = _pack_by_id(data)
    if not pack: return JSONResponse({'detail': 'word_pack_not_found'}, status_code=404)
    return _pack_result(pack, uid)


@rt('/word_packs/create', methods=['post'])
async def create_word_pack(req: Request):
    data, uid = await _pack_request(req)
    if 'name' not in data or 'words' not in data: raise HTTPException(422, 'Provide name and words')
    pack = WordPack(author_id=uid, games='alias,codenames')
    _edit_pack(pack, data)
    wordpacks.insert(pack)
    return _pack_result(pack, uid)


@rt('/word_packs/update', methods=['post'])
async def update_word_pack(req: Request):
    data, uid = await _pack_request(req)
    pack = _pack_by_id(data)
    if not pack: return JSONResponse({'detail': 'word_pack_not_found'}, status_code=404)
    if pack.author_id != uid: raise HTTPException(403, 'You can only edit your own wordpacks')
    _edit_pack(pack, data)
    wordpacks.update(pack)
    return _pack_result(pack, uid)


@rt('/state', methods=['post'])
async def state(req: Request):
    data = await _body(req)
    handle = str(data.get('player_session', ''))
    session, lobby, member = _player(handle)
    snapshot = _with_lobby_chat(_adapter(lobby).snapshot(lobby, member), lobby)
    previous = _recall(session, lobby, snapshot, bool(data.get('full')))
    # the same envelope either way, so a reader never has to branch on `full`
    response = {'full': previous is None, 'revision': snapshot['revision'],
                'state': snapshot if previous is None else None,
                'changes': {} if previous is None else
                           {key: value for key, value in snapshot.items()
                            if key not in ALWAYS_SENT and previous.get(key) != value}}
    response.update({key: snapshot[key] for key in ALWAYS_SENT if key in snapshot})
    return response


@rt('/action', methods=['post'])
async def action(req: Request):
    data = await _body(req)
    _, lobby, member = _player(data.get('player_session'))
    name, arguments = str(data.get('action', '')), data.get('arguments') or {}
    try:
        result = (await say_as(lobby, member, str(arguments.get('text', ''))) if name == 'lobby_say'
                  else await _adapter(lobby).action(lobby, member, name, arguments))
    except ActionRejected as error:
        return JSONResponse({'ok': False, 'message': str(error), 'revision': lobby.revision}, status_code=409)
    return asdict(result)


@rt('/events', methods=['post'])
async def events(req: Request):
    data = await _body(req)
    _, lobby, member = _player(data.get('player_session'))
    try: after, timeout_seconds = int(data.get('cursor', 0)), int(data.get('timeout_seconds', 25))
    except (TypeError, ValueError): raise HTTPException(400, 'invalid_cursor_or_timeout')
    if after < 0: raise HTTPException(400, 'cursor_must_be_non_negative')
    timeout_seconds = min(max(timeout_seconds, 1), 25)
    repo = DI.get(LobbyEventRepo)

    def payload():
        found = repo.after(lobby.id, after)
        events = []
        for event in found:
            adapter = agent_games.get(event.game)
            events.append({'sequence': event.revision, 'revision': event.revision,
                           'topics': event.topic_list(),
                           'happened': adapter.render(member, set(event.topic_list()), event.facts())
                           if adapter else []})
        return {'events': events, 'next_cursor': found[-1].revision if found else after}

    queue = asyncio.Queue(maxsize=1)

    def enqueue(event: LobbyChanged, changed_lobby):
        if changed_lobby.id == lobby.id and not queue.full(): queue.put_nowait(event)

    unsubscribe = lobby_events.subscribe(enqueue)
    try:
        result = payload()
        if result['events']: return result
        try: await asyncio.wait_for(queue.get(), timeout_seconds)
        except TimeoutError: return result
        return payload()
    finally: unsubscribe()


@rt('/leave', methods=['post'])
async def leave(req: Request):
    data = await _body(req)
    session, lobby, member = _player(data.get('player_session'))
    if lobby.locked: raise HTTPException(409, 'game_in_progress')
    sessions.close(data['player_session'])
    _last_seen.pop(session.handle_hash, None)
    if lobbies.leave(lobby, member.uid) is not None:
        await lobby_events.publish(lobby, 'roster', 'game')
    return {'ok': True, 'message': 'Left lobby', 'revision': lobby.revision}
