import asyncio

import httpx
import pytest

from meme_games_mcp.client import GameAPIError, GameClient, Settings


def test_posts_keep_the_client_timeout_and_a_plain_409_is_an_error():
    calls = {'n': 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls['n'] += 1
        if request.url.path.endswith('/join'): calls['timeout'] = request.extensions.get('timeout')
        if calls['n'] == 1: return httpx.Response(200, json={'ok': True})
        if calls['n'] == 2: return httpx.Response(409, text='unsupported_game:alias')
        return httpx.Response(409, json={'ok': False, 'message': 'not now'})

    async def run():
        client = GameClient(Settings('http://game.test', 'secret', 'token', (), ()))
        await client.http.aclose()
        client.http = httpx.AsyncClient(transport=httpx.MockTransport(handler),
                                        base_url='http://game.test', timeout=15)
        try:
            await client.join('room', 'Ada')
            with pytest.raises(GameAPIError): await client.action('mgps_x', 'look', {})
            assert await client.action('mgps_x', 'look', {}) == {'ok': False, 'message': 'not now'}
        finally:
            await client.http.aclose()

    asyncio.run(run())
    assert calls['timeout']['connect'] == 15.0
