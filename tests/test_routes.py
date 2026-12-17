"""Route registration order: action paths must not be swallowed by /{lobby_id}."""
from starlette.testclient import TestClient
from meme_games.core import DI
from meme_games.domain import LobbyService
from meme_games.main import app
from meme_games.apps.alias.domain.game import StateMachine

service = DI.get(LobbyService)

ACTION_PATHS = ['/alias/vote', '/alias/guess', '/alias/start_game', '/whoami/play', '/whoami/notes',
                '/codenames/join_team', '/codenames/start_game', '/codenames/vote_card',
                '/hivemind/play', '/hivemind/advance', '/hivemind/set_word',
                '/hivemind/set_ready', '/hivemind/edit_word',
                '/literallyme/play', '/literallyme/answer', '/literallyme/vote', '/literallyme/advance']


def test_action_routes_do_not_create_lobbies():
    with TestClient(app, client=("10.0.0.1", 1), raise_server_exceptions=False) as c:
        before = set(service.lobbies)
        for path in ACTION_PATHS:
            c.get(path, follow_redirects=False)
        assert set(service.lobbies) == before, f'action GETs created {set(service.lobbies) - before}'


def test_lobby_route_still_works():
    with TestClient(app, client=("10.0.0.2", 1)) as c:
        assert c.get('/alias/abc12', headers={'user-agent': 'Mozilla/5.0 Firefox'}).status_code == 200
        assert 'abc12' in service.lobbies


def test_word_packs_is_a_navbar_button_not_a_game():
    from meme_games.apps.shared.utils import GAME_PAGES, PAGES_REGISTRY

    assert 'Word Packs' not in PAGES_REGISTRY, 'the dropdown lists games only'
    assert all(name != 'Word Packs' for name, _ in GAME_PAGES.values())
    with TestClient(app, client=("10.0.0.9", 1)) as c:
        page = c.get('/', headers={'user-agent': 'Mozilla/5.0 Firefox'})
        assert page.status_code == 200
        assert 'Word Packs' in page.text, 'it still needs its own way in'
        assert c.get('/word_packs', headers={'user-agent': 'Mozilla/5.0 Firefox'}).status_code == 200


def test_no_route_shadows_a_later_one():
    """A parameterised path registered before a literal sibling shadows it."""
    seen_param_prefixes = []
    for route in app.router.routes:
        path = getattr(route, 'path', '')
        if '{' in path:
            seen_param_prefixes.append(path[:path.index('{')])
        else:
            shadowing = [p for p in seen_param_prefixes if path.startswith(p) and '/' not in path[len(p):]]
            assert not shadowing, f'{path} is shadowed by {shadowing}'


def test_alias_joining_another_team_removes_the_old_membership():
    headers = {'user-agent': 'Mozilla/5.0 Firefox'}
    with TestClient(app, client=("10.0.0.3", 1)) as host, TestClient(app, client=("10.0.0.4", 1)) as guest:
        host.get('/alias/team-move', headers=headers)
        host.post('/alias/new_team', headers=headers)
        guest.get('/alias/team-move', headers=headers)
        guest.post('/alias/new_team', headers=headers)
        lobby = service.lobbies['team-move']
        guest_member = next(member for member in lobby.members.values() if member != lobby.host)
        target = lobby.state.team_by_player(guest_member)

        host.post(f'/alias/join_team?team_id={target.id}', headers=headers)

        memberships = [team for team in lobby.state.teams.values() if lobby.host in team]
        assert memberships == [target]


def test_alias_host_can_pause_resume_and_restart_without_losing_teams():
    headers = {'user-agent': 'Mozilla/5.0 Firefox'}
    with TestClient(app, client=("10.0.0.5", 1)) as host:
        host.get('/alias/host-actions', headers=headers)
        lobby = service.lobbies['host-actions']
        member = lobby.host
        member.play()
        team = lobby.state.create_team()
        team.append(member)
        team.points = 8
        lobby.state.state = StateMachine.ROUND_PLAYING
        lobby.state.active_team = team
        lobby.state.active_player = member
        lobby.state.active_word = 'apple'
        lobby.state.timer.set(30)

        host.post('/alias/pause_game', headers=headers)
        assert lobby.state.timer.paused
        host.post('/alias/pause_game', headers=headers)
        assert not lobby.state.timer.paused
        host.post('/alias/restart_game', headers=headers)

        assert lobby.state.state == StateMachine.WAITING_FOR_PLAYERS
        assert lobby.state.team_by_player(member) is team
        assert team.points == 0


def test_alias_player_words_setting_starts_word_collection():
    headers = {'user-agent': 'Mozilla/5.0 Firefox', 'HX-Request': 'true'}
    with TestClient(app, client=("10.0.0.7", 1)) as host:
        host.get('/alias/player-words-start', headers=headers)
        lobby = service.lobbies['player-words-start']
        lobby.host.play()
        team = lobby.state.create_team()
        team.append(lobby.host)

        host.post('/alias/update_settings', headers=headers, data={
            'time_limit': '60', 'word_collection_time': '60', 'max_score': '40',
            'max_teams': '4', 'player_words': 'on', 'disable_skip': 'on',
        })
        pack = lobby.state.config.wordpack
        host.post('/alias/select_pack', headers=headers, data={'id': pack.id})
        host.post('/alias/random_wordpack', headers=headers)
        assert lobby.state.config.wordpack is pack
        host.post('/alias/start_game', headers=headers)

        assert lobby.state.config.player_words
        assert lobby.state.hides_skipped_words()
        assert lobby.state.config.disable_skip
        assert lobby.state.state == StateMachine.COLLECTING_WORDS

        lobby.state.state = StateMachine.ROUND_PLAYING
        lobby.state.active_word = 'apple'
        lobby.state.timer.set(60)
        host.post('/alias/guess?correct=false', headers=headers)
        assert lobby.state.active_word == 'apple'
        assert lobby.state.guess_log == []


def test_alias_settings_update_reaches_other_members() -> None:
    headers = {'user-agent': 'Mozilla/5.0 Firefox', 'HX-Request': 'true'}
    with TestClient(app, client=("10.0.0.10", 1)) as host, TestClient(app, client=("10.0.0.11", 1)) as guest:
        host.get('/alias/settings-notify', headers=headers)
        guest.get('/alias/settings-notify', headers=headers)

        with guest.websocket_connect('/ws/alias') as websocket:
            websocket.receive_text()
            response = host.post('/alias/update_settings', headers=headers, data={
                'time_limit': '45', 'word_collection_time': '90', 'max_score': '30',
                'max_teams': '3', 'hide_skipped_words': 'on',
            })
            update = websocket.receive_text()

        assert response.status_code == 200
        lobby = service.lobbies['settings-notify']
        assert lobby.state.config.time_limit == 45
        assert lobby.state.config.hide_skipped_words
        assert 'Config updated' in response.text
        assert 'id="alias-config"' in response.text
        box = response.text[response.text.rfind('<input', 0, response.text.find('id="hide-skipped-words"')):response.text.find('id="hide-skipped-words"')]
        assert 'name="hide_skipped_words"' in box and 'checked' in box
        assert 'Config updated' in update and 'id="game"' in update
        assert 'id="alias-config"' in update and 'value="45"' in update
        assert 'hx-post="/alias/update_settings"' not in update


def test_alias_settings_keep_the_selected_wordpack() -> None:
    headers = {'user-agent': 'Mozilla/5.0 Firefox', 'HX-Request': 'true'}
    with TestClient(app, client=("10.0.0.12", 1)) as host:
        host.get('/alias/settings-pack', headers=headers)
        lobby = service.lobbies['settings-pack']
        pack = lobby.state.config.wordpack
        host.post('/alias/update_settings', headers=headers, data={
            'time_limit': '50', 'word_collection_time': '60', 'max_score': '40',
            'max_teams': '4', 'disable_skip': 'on',
        })
        assert lobby.state.config.wordpack is pack
        assert lobby.state.config.disable_skip
        assert not lobby.state.config.hide_skipped_words


def test_vote_without_an_active_team_is_refused() -> None:
    headers = {'user-agent': 'Mozilla/5.0 Firefox', 'HX-Request': 'true'}
    with TestClient(app, client=("10.0.0.14", 1)) as host:
        host.get('/alias/no-active-team', headers=headers)
        lobby = service.lobbies['no-active-team']
        lobby.state.state = StateMachine.VOTING_TO_START
        lobby.state.active_team = None

        response = host.post('/alias/vote?voted=true', headers=headers)

        assert response.status_code == 200
        assert 'Cannot vote now' in response.text
        assert lobby.state.votes == set()


def test_stale_alias_socket_does_not_drop_the_live_one_or_the_round():
    headers = {'user-agent': 'Mozilla/5.0 Firefox'}
    with TestClient(app, client=("10.0.0.13", 1)) as client:
        client.get('/alias/reconnect-round', headers=headers)
        lobby = service.lobbies['reconnect-round']
        game = lobby.state
        first = client.websocket_connect('/ws/alias')
        stale = first.__enter__()
        try:
            stale.receive_text()
            live = client.websocket_connect('/ws/alias').__enter__()
            try:
                live.receive_text()
                game.active_word = 'durian'
                game.word_pool = ['kiwi', 'plum']
                game.turn = 3
                stale.__exit__(None, None, None)
                stale = None
                member = lobby.get_member(lobby.host.uid)
                assert member.is_connected
                assert game.active_word == 'durian'
                assert game.word_pool == ['kiwi', 'plum']
                assert game.turn == 3
                assert game.state == StateMachine.WAITING_FOR_PLAYERS
            finally:
                live.__exit__(None, None, None)
        finally:
            if stale is not None: stale.__exit__(None, None, None)


def test_pages_are_never_served_from_the_browser_cache():
    """A cached page replays state the server has moved past, e.g. a nickname prompt
    for a user who has since been named."""
    with TestClient(app, client=("10.0.0.3", 1)) as c:
        page = c.get('/whoami/cache1', headers={'user-agent': 'Mozilla/5.0 Firefox'})
        assert page.headers['cache-control'] == 'no-store'


def test_static_files_keep_their_own_caching():
    with TestClient(app, client=("10.0.0.4", 1)) as c:
        css = c.get('/static/styles/app.css')
        assert css.status_code == 200
        assert 'max-age' in css.headers['cache-control']


def test_word_packs_is_a_navbar_button_not_a_game():
    from meme_games.apps.shared.utils import PAGES_REGISTRY
    assert 'Word Packs' not in PAGES_REGISTRY
    with TestClient(app, client=("10.0.0.6", 1)) as c:
        home = c.get('/', headers={'user-agent': 'Mozilla/5.0 Firefox'})
        assert 'Word Packs' in home.text
        assert c.get('/word_packs/', headers={'user-agent': 'Mozilla/5.0 Firefox'}).status_code == 200


def test_static_files_stay_inside_public_directories_and_live2d_is_only_on_404():
    from starlette.exceptions import HTTPException
    from meme_games.core.middleware.bot_filter import BotFilterMiddleware
    from meme_games.main import public_file

    with TestClient(app, client=('10.0.0.40', 1)) as client:
        assert client.get('/requirements.txt').status_code == 404
        assert client.get('/static/images/favicon.ico').status_code == 200
        assert client.get('/static/no-such-file.png').status_code == 404
        home = client.get('/', headers={'user-agent': 'Mozilla/5.0 Firefox'})
        assert 'live2dcubismcore' not in home.text
        missing = client.get('/nope', headers={'user-agent': 'Mozilla/5.0 Firefox'})
        assert 'live2dcubismcore.min.js' in missing.text
        assert client.get('/word_packs/save', params={'name': 'x', 'words': 'y'}).status_code == 405
    try: public_file('static/../../requirements', 'txt')
    except HTTPException as error: assert error.status_code == 404
    else: raise AssertionError('path escaped the static directory')
    middleware = BotFilterMiddleware(None)
    assert middleware._is_lobby_route('/hivemind/friday', 'GET')


def test_reloaded_lobby_gets_a_state_for_a_game_that_is_not_persisted():
    from meme_games.apps.alias.domain.game import ALIAS, GameState
    from meme_games.domain.lobby.lobby import Lobby

    lobby = Lobby('reload-alias', current_game=ALIAS, persistent=True, states_json='{}')
    lobby.load_states()
    assert isinstance(lobby.state, GameState)


def test_public_404_is_the_normal_html_page():
    with TestClient(app, client=("10.0.0.5", 1)) as c:
        response = c.get('/this-page-does-not-exist', headers={'user-agent': 'Mozilla/5.0 Firefox'})
        assert response.status_code == 404
        assert response.headers['content-type'].startswith('text/html')
        assert '<title>Not Found</title>' in response.text
        assert 'data-page="not-found"' in response.text
