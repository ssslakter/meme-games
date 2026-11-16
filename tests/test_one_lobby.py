"""A person sits in one lobby, unless a game already in progress will not let them leave."""
import asyncio

from fasthtml.common import to_xml

from meme_games.apps.shared.actions import ActionRejected
from meme_games.apps.whoami.actions import whoami_actions
from meme_games.apps.whoami.domain import WHOAMI
from meme_games.apps.whoami.monitor import LobbyInfo
from meme_games.core import DI
from meme_games.domain import BASIC_GAME, ELSEWHERE, LobbyService
from meme_games.domain.user import UserManager


service = DI.get(LobbyService)
users = DI.get(UserManager)


def _drop(*ids: str) -> None:
    for lobby_id in ids: service.delete_lobby(lobby_id)


def test_opening_a_free_lobby_drops_the_previous_one():
    user = users.create(name='mover')
    try:
        service.get_or_create(user, 'seat-one', BASIC_GAME)
        second, _ = service.get_or_create(user, 'seat-two', BASIC_GAME)
        assert user.uid in second.members
        assert service.get_lobby('seat-one') is None
    finally:
        _drop('seat-two')


def test_a_running_game_is_not_abandoned_for_a_new_lobby():
    user = users.create(name='busy')
    try:
        first, _ = service.get_or_create(user, 'busy-one', BASIC_GAME)
        first.lock()
        second, _ = service.get_or_create(user, 'busy-two', BASIC_GAME)
        assert user.uid in first.members
        assert not second.get_member(user.uid).is_player
        assert service.elsewhere(user.uid, second.id)
    finally:
        _drop('busy-one', 'busy-two')


def test_start_is_refused_until_the_other_lobby_is_left():
    user = users.create(name='stuck-host')
    try:
        first, _ = service.get_or_create(user, 'stuck-one', WHOAMI)
        first.lock()
        second, _ = service.get_or_create(user, 'stuck-two', WHOAMI)
        try: asyncio.run(whoami_actions.start(second, second.host))
        except ActionRejected as error: assert str(error) == ELSEWHERE
        else: raise AssertionError('start should be refused')
        assert second.locked is False
    finally:
        _drop('stuck-one', 'stuck-two')


def test_monitor_lists_players_and_ignores_spectators():
    host = users.create(name='Ada')
    try:
        lobby = service.create_lobby(host, 'mon-players', BASIC_GAME)
        lobby.host.play()
        lobby.create_member(users.create(name='Bea'))
        markup = to_xml(LobbyInfo(lobby))
        assert 'Ada' in markup and 'Bea' not in markup
        assert '1 player' in markup

        waiting = service.create_lobby(users.create(name='Cleo'), 'mon-empty', BASIC_GAME)
        empty = to_xml(LobbyInfo(waiting))
        assert '0 players' in empty and 'Cleo' not in empty
    finally:
        _drop('mon-players', 'mon-empty')
