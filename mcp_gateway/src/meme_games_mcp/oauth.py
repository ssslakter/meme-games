"""OAuth for the ChatGPT MCP client. Lobby membership remains a separate capability."""
import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from urllib.parse import urlencode, urlsplit

from mcp.server.auth.handlers.register import RegistrationHandler
from mcp.server.auth.provider import AccessToken, RegistrationError
from mcp.server.auth.routes import build_metadata, create_protected_resource_routes
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route

SCOPE = 'games.play'
CALLBACK = 'https://chatgpt.com/connector_platform_oauth_redirect'
CLIENT_METHODS = ['client_secret_post', 'none']
CODE_TTL = 120
ACCESS_TTL = 3600
REFRESH_TTL = 30 * 86400
NO_STORE = {'Cache-Control': 'no-store', 'Pragma': 'no-cache', 'Referrer-Policy': 'no-referrer'}
COOKIE = '__Host-meme-games-consent'


def digest(value: str) -> bytes:
    return hashlib.sha256(value.encode()).digest()


def error(name: str, status=400):
    return JSONResponse({'error': name}, status, headers=NO_STORE)


class OAuth:
    def __init__(self, issuer: str, access_key: str, db_path: str):
        issuer = issuer.removesuffix('/')
        url = urlsplit(issuer)
        if (url.scheme != 'https' or not url.hostname or url.username is not None
                or issuer != f'https://{url.netloc}'):
            raise ValueError('MCP_OAUTH_ISSUER must be an HTTPS origin without a path')
        if not db_path or db_path == ':memory:':
            raise ValueError('MCP_OAUTH_DB must be a persistent SQLite path')
        if not access_key.strip():
            raise ValueError('MCP_OAUTH_ACCESS_KEY is required for OAuth')
        self.key = access_key.encode()
        self.auth = AuthSettings(issuer_url=issuer, resource_server_url=issuer + '/mcp',
                                 required_scopes=[SCOPE])
        self.issuer = str(self.auth.issuer_url)
        self.resource = str(self.auth.resource_server_url)
        self.db_path = db_path
        with self.database() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS clients (
                    id TEXT PRIMARY KEY, secret_hash BLOB, refresh INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS grants (
                    subject TEXT PRIMARY KEY, client TEXT NOT NULL, resource TEXT NOT NULL,
                    code BLOB UNIQUE, challenge TEXT, expires INTEGER NOT NULL,
                    access BLOB UNIQUE, access_expires INTEGER, refresh BLOB UNIQUE
                );
                CREATE INDEX IF NOT EXISTS grants_expiry ON grants(expires);
            """)

    @contextmanager
    def database(self):
        with closing(sqlite3.connect(self.db_path)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    def routes(self):
        registration = ClientRegistrationOptions(enabled=True, valid_scopes=[SCOPE], default_scopes=[SCOPE])
        metadata = build_metadata(self.auth.issuer_url, None, registration, RevocationOptions(enabled=True))
        metadata.token_endpoint_auth_methods_supported = CLIENT_METHODS
        metadata.revocation_endpoint_auth_methods_supported = CLIENT_METHODS
        metadata.authorization_response_iss_parameter_supported = True
        register = RegistrationHandler(self, registration)

        async def discovery(request):
            return JSONResponse(metadata.model_dump(mode='json', exclude_none=True))

        async def register_client(request):
            response = await register.handle(request)
            response.headers.update(NO_STORE)
            return response

        # The SDK serves the path-specific RFC 9728 document. Also support root discovery.
        resource_route, = create_protected_resource_routes(
            self.auth.resource_server_url, [self.auth.issuer_url], [SCOPE])
        return [
            Route('/.well-known/oauth-protected-resource', resource_route.endpoint, methods=['GET', 'OPTIONS']),
            Route('/.well-known/oauth-authorization-server', discovery),
            Route('/register', register_client, methods=['POST']),
            Route('/authorize', self.authorize, methods=['GET', 'POST']),
            Route('/token', self.token, methods=['POST']),
            Route('/revoke', self.revoke, methods=['POST']),
        ]

    async def register_client(self, client):
        """The SDK validates registration metadata and generates the client credentials."""
        if not client.redirect_uris or [str(u) for u in client.redirect_uris] != [CALLBACK]:
            raise RegistrationError('invalid_redirect_uri')
        if (client.token_endpoint_auth_method not in CLIENT_METHODS or client.scope != SCOPE
                or client.response_types != ['code']
                or set(client.grant_types) - {'authorization_code', 'refresh_token'}):
            raise RegistrationError('invalid_client_metadata')
        secret = digest(client.client_secret) if client.client_secret else None
        with self.database() as db:
            db.execute('INSERT INTO clients VALUES (?, ?, ?)',
                       (client.client_id, secret, 'refresh_token' in client.grant_types))

    def client(self, client_id):
        with self.database() as db:
            return db.execute('SELECT * FROM clients WHERE id = ?', (client_id,)).fetchone()

    async def authorize(self, request: Request):
        params = request.query_params
        client_id = params.get('client_id')
        if (len(params) != len(params.multi_items()) or params.get('redirect_uri') != CALLBACK
                or not client_id or not self.client(client_id)):
            return error('invalid_request')

        def callback(**result):
            result['iss'] = self.issuer
            if 'state' in params:
                result['state'] = params['state']
            return RedirectResponse(CALLBACK + '?' + urlencode(result), 303, headers=NO_STORE)

        if params.get('response_type') != 'code':
            return callback(error='unsupported_response_type')
        if params.get('scope', SCOPE) != SCOPE:
            return callback(error='invalid_scope')
        if params.get('resource') != self.resource:
            return callback(error='invalid_target')
        challenge = params.get('code_challenge', '')
        if params.get('code_challenge_method') != 'S256' or not re.fullmatch('[a-zA-Z0-9_-]{43}', challenge):
            return callback(error='invalid_request')

        # Bind the consent POST to both this browser and the exact authorization request.
        query = request.scope['query_string']
        if request.method == 'GET':
            nonce = secrets.token_urlsafe(32)
            response = consent_page(nonce)
            response.set_cookie(COOKIE, hashlib.sha256(query + nonce.encode()).hexdigest(),
                                secure=True, httponly=True, samesite='strict', max_age=600)
            return response
        form = await read_form(request)
        if (not form or not re.fullmatch('[a-zA-Z0-9_-]{43}', form.get('nonce', ''))
                or request.headers.get('origin') != self.issuer):
            return error('invalid_request', 403)
        expected = hashlib.sha256(query + form['nonce'].encode()).hexdigest()
        if not hmac.compare_digest(request.cookies.get(COOKIE, '').encode(), expected.encode()):
            return error('invalid_request', 403)
        if form.get('decision') != 'allow':
            response = callback(error='access_denied')
        elif not hmac.compare_digest(form.get('key', '').encode(), self.key):
            return consent_page(form['nonce'], failed=True)
        else:
            code = secrets.token_urlsafe(32)
            now = int(time.time())
            with self.database() as db:
                db.execute('DELETE FROM grants WHERE expires <= ?', (now,))
                db.execute('''INSERT INTO grants(subject, client, resource, code, challenge, expires)
                              VALUES (?, ?, ?, ?, ?, ?)''',
                           (secrets.token_urlsafe(24), client_id, self.resource, digest(code), challenge, now + CODE_TTL))
            response = callback(code=code)
        response.delete_cookie(COOKIE, secure=True, httponly=True, samesite='strict')
        return response

    def authenticate(self, form):
        client = self.client(form.get('client_id'))
        if not client:
            return None
        if client['secret_hash'] is None:
            return client if 'client_secret' not in form else None
        if hmac.compare_digest(client['secret_hash'], digest(form.get('client_secret', ''))):
            return client

    async def token(self, request: Request):
        form = await read_form(request)
        if not form:
            return error('invalid_request')
        client = self.authenticate(form)
        if not client:
            return error('invalid_client', 401)
        if form.get('scope', SCOPE) != SCOPE:
            return error('invalid_scope')
        # A refresh without an explicit resource inherits the original grant's audience.
        resource = form.get('resource', self.resource if form.get('grant_type') == 'refresh_token' else None)
        if resource != self.resource:
            return error('invalid_target')

        now = int(time.time())
        access = secrets.token_urlsafe(32)
        refresh = secrets.token_urlsafe(32) if client['refresh'] else None
        if form.get('grant_type') == 'authorization_code':
            verifier = form.get('code_verifier', '')
            if (form.get('redirect_uri') != CALLBACK or not form.get('code')
                    or not re.fullmatch(r'[A-Za-z0-9._~-]{43,128}', verifier)):
                return error('invalid_grant')
            challenge = base64.urlsafe_b64encode(digest(verifier)).decode().rstrip('=')
            match = 'code = ? AND challenge = ?'
            values = (digest(form['code']), challenge)
        elif form.get('grant_type') == 'refresh_token':
            if not refresh or not form.get('refresh_token'):
                return error('invalid_grant')
            match = 'refresh = ?'
            values = (digest(form['refresh_token']),)
        else:
            return error('unsupported_grant_type')

        # One conditional write consumes the code or rotates the pair even for concurrent exchanges.
        with self.database() as db:
            updated = db.execute(f'''UPDATE grants SET code = NULL, challenge = NULL,
                    access = ?, access_expires = ?, refresh = ?, expires = ?
                WHERE client = ? AND resource = ? AND expires > ? AND {match}''',
                (digest(access), now + ACCESS_TTL, digest(refresh) if refresh else None,
                 now + (REFRESH_TTL if refresh else ACCESS_TTL), client['id'], self.resource, now, *values))
            if not updated.rowcount:
                return error('invalid_grant')
        result = dict(access_token=access, token_type='Bearer', expires_in=ACCESS_TTL, scope=SCOPE)
        if refresh:
            result['refresh_token'] = refresh
        return JSONResponse(result, headers=NO_STORE)

    async def revoke(self, request: Request):
        form = await read_form(request)
        if not form or not form.get('token'):
            return error('invalid_request')
        client = self.authenticate(form)
        if not client:
            return error('invalid_client', 401)
        token = digest(form['token'])
        with self.database() as db:
            db.execute('DELETE FROM grants WHERE client = ? AND resource = ? AND (access = ? OR refresh = ?)',
                       (client['id'], self.resource, token, token))
        return Response(headers=NO_STORE)

    async def verify_token(self, token: str) -> AccessToken | None:
        with self.database() as db:
            grant = db.execute('''SELECT * FROM grants WHERE access = ? AND resource = ? AND access_expires > ?''',
                               (digest(token), self.resource, int(time.time()))).fetchone()
        if grant:
            return AccessToken(token=token, client_id=grant['client'], subject=grant['subject'],
                               resource=self.resource, expires_at=grant['access_expires'],
                               claims={'iss': self.issuer}, scopes=[SCOPE])


async def read_form(request):
    if request.headers.get('content-type', '').partition(';')[0].strip().lower() != 'application/x-www-form-urlencoded':
        return None
    form = await request.form()
    if len(form) == len(form.multi_items()):
        return form


def consent_page(nonce, failed=False):
    message = '<p role="alert">Incorrect access key. Try again.</p>' if failed else ''
    return HTMLResponse(f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Connect ChatGPT · Meme Games</title>
<style>
body {{margin: 12vh auto; max-width: 26rem; padding: 1.5rem; font: 1rem/1.5 system-ui; color: #242328}}
input, button {{border: 1px solid #bbb; padding: .65rem; border-radius: .5rem; font: inherit}}
input {{display: block; width: 100%; box-sizing: border-box; margin: .4rem 0 1.2rem}}
button {{cursor: pointer; background: white}} button[value=allow] {{background: #ffda44; border-color: #ffda44}}
</style>
<main><strong>Meme Games</strong><h1>Connect ChatGPT?</h1>
<p>ChatGPT will be able to join agent-enabled lobbies, read game state and chat, send messages,
and play as its own player. It cannot control your browser player.</p>
<form method="post"><input type="hidden" name="nonce" value="{nonce}">
<label>Access key from your server operator<input type="password" name="key" required></label>
{message}<button name="decision" value="allow">Allow access</button>
<button name="decision" value="deny" formnovalidate>Cancel</button></form></main></html>""",
        status_code=403 if failed else 200, headers={
            # A no-referrer form sends Origin: null, which would fail the consent check.
            **NO_STORE, 'Referrer-Policy': 'same-origin',
            'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        })
