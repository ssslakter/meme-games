import os, tempfile
from pathlib import Path

import pytest

# every test module shares one throwaway database, set before meme_games is imported
os.environ.setdefault('DB_PATH', str(Path(tempfile.mkdtemp()) / 'test.db'))


@pytest.fixture(autouse=True)
def release_test_lobbies():
    """Earlier tests must not use up the live lobby slots for later games."""
    from meme_games.core import DI
    from meme_games.domain import LobbyService
    service = DI.get(LobbyService)
    existing = set(service.lobbies)
    yield
    for lobby_id in service.lobbies.keys() - existing:
        service.evict_lobby(lobby_id)
