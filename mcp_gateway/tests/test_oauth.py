import base64
import hashlib
import json
import re
import sqlite3
from dataclasses import replace
from urllib.parse import parse_qs, urlsplit

import pytest
from starlette.testclient import TestClient

from meme_games_mcp.client import Settings
from meme_games_mcp.consent import ConsentPage
from meme_games_mcp.server import build_gateway
from test_gateway import FakeGameClient


ISSUER = 'https://games.example.org'
RESOURCE = ISSUER + '/mcp'
CALLBACK = 'https://chatgpt.com/connector_platform_oauth_redirect'
VERIFIER = 'a' * 64
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).decode().rstrip('=')
KEY = 'separate deployment access key'
STATE = 'unchanged + /?&='
HEADERS = {'accept': 'application/json, text/event-stream'}


@pytest.fixture
def settings(tmp_path):
    return Settings('http://app', 'private', '', ('games.example.org',), (),
                    ISSUER, KEY, str(tmp_path / 'oauth.db'))


def gateway(settings):
    app, _, _ = build_gateway(settings, FakeGameClient())
    return TestClient(app, base_url=ISSUER, follow_redirects=False)


@pytest.fixture
def http(settings):
    with gateway(settings) as client:
        yield client


def register(http, method='client_secret_post'):
    response = http.post('/register', json={'redirect_uris': [CALLBACK], 'token_endpoint_auth_method': method})
    assert response.status_code == 201
    assert response.headers['cache-control'] == 'no-store'
    return {k: v for k, v in response.json().items() if k in ('client_id', 'client_secret')}


def authorization(client):
    return dict(client_id=client['client_id'], redirect_uri=CALLBACK, response_type='code',
                code_challenge=CHALLENGE, code_challenge_method='S256', resource=RESOURCE,
                scope='games.play', state=STATE)


def callback(response):
    assert response.status_code == 303
    location = response.headers['location']
    assert location.startswith(CALLBACK + '?')
    result = parse_qs(urlsplit(location).query)
    assert result.pop('iss') == [ISSUER] and result.pop('state') == [STATE]
    return result


def consent(http, params):
    page = http.get('/authorize', params=params)
    assert page.status_code == 200 and 'Connect ChatGPT?' in page.text
    assert page.headers['referrer-policy'] == 'same-origin'
    assert KEY not in page.text and 'private' not in page.text
    nonce = re.search('name="nonce" value="([^"]+)"', page.text)[1]
    return dict(nonce=nonce, decision='allow', key=KEY)


def exchange_request(http, client):
    params = authorization(client)
    form = consent(http, params)
    result = callback(http.post('/authorize', params=params, data=form, headers={'origin': ISSUER}))
    return dict(**client, grant_type='authorization_code', code=result['code'][0], code_verifier=VERIFIER,
                redirect_uri=CALLBACK, resource=RESOURCE)


def initialize(http, token):
    return http.post('/mcp', headers={**HEADERS, 'authorization': f'Bearer {token}'},
                     json={'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                           'params': {'protocolVersion': '2025-11-25', 'capabilities': {},
                                      'clientInfo': {'name': 'test', 'version': '1'}}})


def test_discovery_and_challenge(http):
    response = http.post('/mcp')
    assert response.status_code == 401
    assert f'resource_metadata="{ISSUER}/.well-known/oauth-protected-resource/mcp"' in response.headers['www-authenticate']
    for path in ('/.well-known/oauth-protected-resource', '/.well-known/oauth-protected-resource/mcp'):
        resource = http.get(path).json()
        assert resource['resource'] == RESOURCE
        assert resource['authorization_servers'] == [ISSUER]
        assert resource['scopes_supported'] == ['games.play']
    metadata = http.get('/.well-known/oauth-authorization-server').json()
    assert metadata['issuer'] == ISSUER
    assert metadata['authorization_response_iss_parameter_supported']
    assert metadata['registration_endpoint'] == ISSUER + '/register'
    assert metadata['authorization_endpoint'] == ISSUER + '/authorize'
    assert metadata['token_endpoint'] == ISSUER + '/token'
    assert metadata['code_challenge_methods_supported'] == ['S256']
    for wrong in ('private', 'mgps_player_one', KEY):
        assert initialize(http, wrong).status_code == 401


@pytest.mark.parametrize('method', ['none', 'client_secret_post'])
def test_chatgpt_flow_and_rotation(http, method):
    client = register(http, method)
    exchange = exchange_request(http, client)
    response = http.post('/token', data=exchange)
    assert response.status_code == 200 and response.headers['cache-control'] == 'no-store'
    tokens = response.json()
    assert tokens['token_type'] == 'Bearer' and tokens['scope'] == 'games.play'
    assert http.post('/token', data=exchange).json()['error'] == 'invalid_grant'
    assert initialize(http, tokens['refresh_token']).status_code == 401
    init = initialize(http, tokens['access_token'])
    assert init.status_code == 200
    headers = {**HEADERS, 'mcp-session-id': init.headers['mcp-session-id'],
               'authorization': 'Bearer ' + tokens['access_token'], 'mcp-protocol-version': '2025-11-25'}
    http.post('/mcp', headers=headers, json={'jsonrpc': '2.0', 'method': 'notifications/initialized'})
    tools = http.post('/mcp', headers=headers, json={'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'})
    message = next(json.loads(line[6:]) for line in tools.text.splitlines() if line.startswith('data: '))
    descriptors = message['result']['tools']
    assert {tool['name'] for tool in descriptors} >= {
        'get_game_rules', 'list_word_packs', 'get_word_pack', 'create_word_pack', 'update_word_pack'}
    for tool in descriptors:
        assert tool['_meta']['securitySchemes'] == [{'type': 'oauth2', 'scopes': ['games.play']}]
    call = http.post('/mcp', headers=headers, json={
        'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call',
        'params': {'name': 'join_lobby', 'arguments': {'lobby_code': 'room', 'name': 'Bot'}}})
    assert 'mgps_player_one' in call.text
    refresh = dict(**client, grant_type='refresh_token', refresh_token=tokens['refresh_token'], resource=RESOURCE)
    assert http.post('/token', data={**refresh, 'scope': 'admin'}).json()['error'] == 'invalid_scope'
    renewed = http.post('/token', data=refresh).json()
    assert renewed['refresh_token'] != tokens['refresh_token']
    assert http.post('/token', data=refresh).json()['error'] == 'invalid_grant'
    assert initialize(http, tokens['access_token']).status_code == 401
    assert initialize(http, renewed['access_token']).status_code == 200
    assert http.post('/revoke', data={**client, 'token': renewed['access_token']}).status_code == 200
    assert initialize(http, renewed['access_token']).status_code == 401
    assert http.post('/token', data={**refresh, 'refresh_token': renewed['refresh_token']}).status_code == 400


def test_registration_and_authorization_validation(http):
    bad_uri = CALLBACK + '/extra'
    assert http.post('/register', json={'redirect_uris': [bad_uri]}).json()['error'] == 'invalid_redirect_uri'
    params = authorization(register(http))
    for override in ({'redirect_uri': bad_uri}, {'client_id': 'unknown'}):
        response = http.get('/authorize', params={**params, **override})
        assert response.status_code == 400 and 'location' not in response.headers
    for field, value, reason in [('scope', 'admin', 'invalid_scope'), ('resource', ISSUER, 'invalid_target'),
                                 ('code_challenge_method', 'plain', 'invalid_request'),
                                 ('code_challenge', '', 'invalid_request')]:
        assert callback(http.get('/authorize', params={**params, field: value})) == {'error': [reason]}


def test_consent_form_and_retry(http):
    params = authorization(register(http))
    page = http.get('/authorize', params=params)
    assert 'enctype="application/x-www-form-urlencoded"' in page.text
    assert 'method="post"' in page.text
    assert 'type="password" name="key" required autocomplete="current-password"' in page.text
    assert 'type="submit" name="decision" value="allow"' in page.text
    assert 'type="submit" name="decision" value="deny" formnovalidate' in page.text
    assert 'aria-invalid=' not in page.text and 'aria-describedby=' not in page.text
    assert 'public word packs' in page.text and 'role="alert"' not in page.text
    assert '<script' not in page.text
    form = consent(http, params)
    headers = {'origin': ISSUER}
    failed = http.post('/authorize', params=params, data={**form, 'key': 'mistyped-key'}, headers=headers)
    assert failed.status_code == 403 and 'role="alert"' in failed.text
    assert 'aria-invalid="true" aria-describedby="key-error"' in failed.text
    assert 'id="key-error"' in failed.text
    assert 'mistyped-key' not in failed.text and form['nonce'] in failed.text
    assert 'code' in callback(http.post('/authorize', params=params, data=form, headers=headers))


def test_consent_nonce_is_escaped():
    page = ConsentPage("\"'<&>")
    assert 'name="nonce" value="&quot;&#x27;&lt;&amp;&gt;"' in page


def test_consent_is_explicit_and_bound_to_browser_and_request(http):
    params = authorization(register(http))
    form = consent(http, params)
    headers = {'origin': ISSUER}
    for change in ({'key': 'wrong'}, {'nonce': 'wrong'}):
        assert http.post('/authorize', params=params, data={**form, **change}, headers=headers).status_code == 403
    assert http.post('/authorize', params=params, data=form, headers={'origin': 'https://other'}).status_code == 403
    assert http.post('/authorize', params={**params, 'state': 'other'}, data=form, headers=headers).status_code == 403
    deny = http.post('/authorize', params=params, data={'decision': 'deny', 'nonce': form['nonce']}, headers=headers)
    assert callback(deny) == {'error': ['access_denied']}
    assert http.post('/authorize', params=params, data=form, headers=headers).status_code == 403


def test_code_binding_expiration_and_persistence(http, settings):
    client = register(http)
    exchange = exchange_request(http, client)
    for change, reason in [({'client_secret': 'wrong'}, 'invalid_client'), (register(http), 'invalid_grant'),
                           ({'code_verifier': 'b' * 64}, 'invalid_grant'), ({'redirect_uri': ISSUER}, 'invalid_grant'),
                           ({'resource': ISSUER}, 'invalid_target')]:
        assert http.post('/token', data={**exchange, **change}).json()['error'] == reason
    with sqlite3.connect(settings.oauth_db) as db:
        db.execute('UPDATE grants SET expires = 0')
    assert http.post('/token', data=exchange).json()['error'] == 'invalid_grant'
    tokens = http.post('/token', data=exchange_request(http, client)).json()
    with gateway(settings) as restarted:
        assert initialize(restarted, tokens['access_token']).status_code == 200
    with sqlite3.connect(settings.oauth_db) as db:
        db.execute('UPDATE grants SET access_expires = 0, expires = 0')
    assert initialize(http, tokens['access_token']).status_code == 401
    refresh = dict(**client, grant_type='refresh_token', refresh_token=tokens['refresh_token'])
    assert http.post('/token', data=refresh).json()['error'] == 'invalid_grant'


def test_configuration_fails_closed(settings):
    for changes in (dict(auth_token='legacy'), dict(oauth_access_key=''), dict(oauth_issuer=''),
                    dict(oauth_access_key='private'), dict(oauth_issuer='http://games.example.org'),
                    dict(oauth_issuer=ISSUER + '/mcp')):
        with pytest.raises(ValueError):
            gateway(replace(settings, **changes))


def test_database_contains_only_digests_of_credentials(http, settings):
    client = register(http)
    exchange = exchange_request(http, client)
    with sqlite3.connect(settings.oauth_db) as db:
        assert db.execute('SELECT secret_hash FROM clients').fetchone()[0] == hashlib.sha256(
            client['client_secret'].encode()).digest()
        assert db.execute('SELECT code FROM grants').fetchone()[0] == hashlib.sha256(exchange['code'].encode()).digest()
    tokens = http.post('/token', data=exchange).json()
    with sqlite3.connect(settings.oauth_db) as db:
        code, access, refresh = db.execute('SELECT code, access, refresh FROM grants').fetchone()
        assert code is None
        assert access == hashlib.sha256(tokens['access_token'].encode()).digest()
        assert refresh == hashlib.sha256(tokens['refresh_token'].encode()).digest()


def test_shared_token_mode_has_no_oauth_endpoints(settings):
    legacy = replace(settings, auth_token='shared', oauth_access_key='', oauth_issuer='')
    with gateway(legacy) as http:
        assert initialize(http, 'shared').status_code == 200
        assert initialize(http, 'private').status_code == 401
        assert http.get('/.well-known/oauth-authorization-server',
                        headers={'authorization': 'Bearer shared'}).status_code == 404
        assert http.post('/register').status_code == 401
