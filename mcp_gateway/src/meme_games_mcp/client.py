from dataclasses import dataclass, field

import httpx


class GameAPIError(RuntimeError):
    def __init__(self, response: httpx.Response):
        try: body = response.json()
        except ValueError: body = response.text
        message = (body.get('detail') or body.get('message')) if isinstance(body, dict) else body
        super().__init__(message or f'Game API returned {response.status_code}')
        self.status_code = response.status_code


@dataclass(frozen=True)
class Settings:
    app_url: str
    gateway_secret: str = field(repr=False)
    auth_token: str = field(repr=False)
    allowed_hosts: tuple[str, ...]
    allowed_origins: tuple[str, ...]
    oauth_issuer: str = ''
    oauth_access_key: str = field(default='', repr=False)
    oauth_db: str = 'oauth.db'

    def __post_init__(self):
        if not self.gateway_secret:
            raise ValueError('MCP_GATEWAY_SECRET is required')
        if self.oauth_issuer or self.oauth_access_key:
            if self.auth_token:
                raise ValueError('Unset MCP_AUTH_TOKEN when enabling OAuth')
            if not self.oauth_issuer or not self.oauth_access_key:
                raise ValueError('OAuth requires MCP_OAUTH_ISSUER and MCP_OAUTH_ACCESS_KEY')
            if self.gateway_secret == self.oauth_access_key:
                raise ValueError('MCP_OAUTH_ACCESS_KEY must differ from MCP_GATEWAY_SECRET')
        elif not self.auth_token:
            raise ValueError('MCP_AUTH_TOKEN or OAuth configuration is required')


class GameClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.http = httpx.AsyncClient(base_url=settings.app_url.rstrip('/'), timeout=15)

    def _headers(self): return {'X-Meme-Games-Gateway': self.settings.gateway_secret}

    async def close(self): await self.http.aclose()

    async def _post(self, path: str, data: dict, timeout=httpx.USE_CLIENT_DEFAULT):
        response = await self.http.post(path, headers=self._headers(), json=data, timeout=timeout)
        if response.is_error: raise GameAPIError(response)
        return response.json()

    async def join(self, lobby_code: str, name: str):
        return await self._post('/join', {'lobby_code': lobby_code, 'name': name})

    async def rules(self, game: str):
        return await self._post('/rules', {'game': game})

    async def word_packs(self, operation: str, player_session: str, **fields):
        data = {key: value for key, value in fields.items() if value is not None}
        return await self._post(f'/word_packs/{operation}', {'player_session': player_session, **data})

    async def state(self, player_session: str, full: bool = False):
        return await self._post('/state', {'player_session': player_session, 'full': full})

    async def action(self, player_session: str, action: str, arguments=None):
        response = await self.http.post('/action', headers=self._headers(), json={
            'player_session': player_session, 'action': action, 'arguments': arguments or {}})
        if response.status_code == 409:
            try: body = response.json()
            except ValueError: raise GameAPIError(response) from None
            if isinstance(body, dict) and 'ok' in body: return body
            raise GameAPIError(response)
        if response.is_error: raise GameAPIError(response)
        return response.json()

    async def wait_events(self, player_session: str, cursor: int, timeout_seconds: int):
        return await self._post('/events', {'player_session': player_session, 'cursor': cursor,
                                             'timeout_seconds': timeout_seconds}, timeout=timeout_seconds + 5)

    async def leave(self, player_session: str):
        return await self._post('/leave', {'player_session': player_session})
