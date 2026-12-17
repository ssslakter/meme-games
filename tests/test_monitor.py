"""Hidden lobbies stay reachable by link, but never appear on the public monitor."""
import pytest
from starlette.testclient import TestClient

from meme_games.core import DI
from meme_games.domain import LobbyService
from meme_games.main import app

service = DI.get(LobbyService)


@pytest.fixture(autouse=True)
def empty_monitor(monkeypatch):
    monkeypatch.setattr(service, 'lobbies', {})
    yield
    for lobby_id in list(service.lobbies):
        service.delete_lobby(lobby_id)


def browser(ip):
    return TestClient(app, client=(ip, 1), headers={'user-agent': 'Mozilla/5.0 Firefox'})


@pytest.mark.parametrize('game', ['alias', 'codenames', 'whoami', 'hivemind', 'wrongchat', 'literallyme'])
@pytest.mark.parametrize('allow_agents', [False, True])
def test_private_creation_and_direct_join(game, allow_agents):
    with browser('10.1.1.1') as host, browser('10.1.1.2') as guest:
        options = {'hidden_from_monitor': '1'}
        if allow_agents: options['allow_agents'] = '1'
        page = host.get(f'/{game}/', params=options)
        lobby_id = page.url.path.split('/')[-1]
        assert page.status_code == 200 and not page.url.query
        assert 'id="hide-from-monitor"' in page.text
        lobby = service.lobbies[lobby_id]
        assert lobby.hidden_from_monitor and lobby.allow_agents == allow_agents
        monitor = guest.get('/monitor').text
        assert 'No public lobbies.' in monitor and page.url.path not in monitor

        joined = guest.get(page.url.path + '?hidden_from_monitor=0')
        assert joined.status_code == 200 and len(lobby.members) == 2
        assert 'id="hide-from-monitor"' not in joined.text
        assert guest.post('/lobby/visibility', params={'lobby_id': lobby_id}).status_code == 403
        assert lobby.hidden_from_monitor


def test_host_can_hide_and_relist_a_lobby_across_games_and_reload():
    with browser('10.1.1.3') as host, browser('10.1.1.4') as visitor:
        lobby_id = 'monitor-visibility-test'
        visibility = f'/lobby/visibility?lobby_id={lobby_id}'
        host.get(f'/whoami/{lobby_id}')
        host.put('/me/name', data={'name': 'Hidden Player'})
        host.post('/whoami/play')
        visitor.get('/alias/visible-room')
        public = visitor.get('/monitor').text
        assert lobby_id in public and 'Hidden Player' in public

        changed = host.post(visibility, data={'hidden_from_monitor': '1'})
        assert changed.status_code == 200 and ' checked ' in changed.text
        assert host.post('/lobby/visibility?lobby_id=visible-room').status_code == 409
        hidden = visitor.get('/monitor').text
        assert lobby_id not in hidden and 'Hidden Player' not in hidden
        assert 'visible-room' in hidden

        service.evict_lobby(lobby_id)
        assert service.get_lobby(lobby_id).hidden_from_monitor
        host.post('/switch_game?game=alias')
        assert lobby_id not in visitor.get('/monitor').text

        assert host.post(visibility).status_code == 200
        assert f'/alias/{lobby_id}' in visitor.get('/monitor').text
