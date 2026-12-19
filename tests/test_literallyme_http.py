"""Literally Me through separate browser sessions and the lobby websocket."""
from contextlib import ExitStack

import pytest
from starlette.testclient import TestClient

from meme_games.apps.word_packs.domain import WordPack, WordPackRepo
from meme_games.core import DI
from meme_games.domain import LobbyService
from meme_games.main import app


@pytest.fixture
def questions():
    repo = DI.get(WordPackRepo)
    pack = repo.upsert(WordPack(name='Friends', games='literallyme', words_=[
        'Where is {name}?', 'Who called {name}?', 'What would {name} text?']))
    yield pack
    repo.delete(pack.id)


@pytest.fixture
def table():
    service = DI.get(LobbyService)
    with ExitStack() as stack:
        def enter(name):
            browser = stack.enter_context(TestClient(app, headers={'user-agent': 'Mozilla/5.0 Firefox'}))
            browser.put('/me/name', data={'name': name})
            assert browser.get('/literallyme/lm-http').status_code == 200
            return browser

        browsers = {name: enter(name) for name in ('Greg', 'Riley', 'Sam')}
        for browser in browsers.values(): browser.post('/literallyme/play')
        spectator = enter('Watcher')
        lobby = service.lobbies['lm-http']
        players = {m.uid: browsers[m.name] for m in lobby.members.values() if m.is_player}
        try:
            yield lobby, players, spectator
        finally:
            service.delete_lobby(lobby.id)


def test_full_match_and_restart(table):
    lobby, players, spectator = table
    host, state = players[lobby.host.uid], lobby.state
    host.post('/literallyme/start_game')
    assert lobby.locked
    featured = set()
    for turn in range(3):
        assert state.phase.value == 'writing'
        featured.add(state.focus_uid)
        current = {'round_id': state.round_id}
        spectator.post('/literallyme/answer', data={**current, 'text': 'intruder'})
        assert not state.answers
        for uid, player in players.items():
            player.post('/literallyme/answer', data={**current, 'text': f'Reply from {lobby.members[uid].name}'})
        assert state.phase.value == 'voting'

        correct, fooled = [uid for uid in players if uid != state.focus_uid]
        real = {**current, 'choice': state.choices.index(state.focus_uid) + 1}
        fake = {**current, 'choice': state.choices.index(correct) + 1}
        spectator.post('/literallyme/vote', data=real)
        players[state.focus_uid].post('/literallyme/vote', data=fake)
        assert not state.votes
        before = state.score(correct)
        players[correct].post('/literallyme/vote', data=real)
        assert state.phase.value == 'voting'
        players[fooled].post('/literallyme/vote', data=fake)
        assert state.phase.value == 'reveal'
        assert state.score(correct) == before + 2
        if turn < 2:
            host.post('/literallyme/advance', data=current)

    assert featured == set(players) and state.finished
    host.post('/literallyme/restart_game')
    assert lobby.state.phase.value == 'waiting' and not lobby.locked
    assert all(lobby.state.score(uid) == 0 for uid in players)


def test_host_controls_and_private_progress_updates(table, questions):
    lobby, players, spectator = table
    host, guest, third = players.values()
    host_uid, guest_uid, third_uid = players
    state = lobby.state
    repo = DI.get(WordPackRepo)
    settings = {'rounds_per_player': 2, 'skip_seen': '1'}
    guest.post('/literallyme/select_pack', data={'id': questions.id})
    guest.post('/literallyme/update_settings', data=settings)
    guest.post('/literallyme/start_game')
    assert state.phase.value == 'waiting' and state.rounds_per_player == 1
    assert not state.skip_seen and state.wordpack.id != questions.id
    host.post('/literallyme/select_pack', data={'id': questions.id})
    host.post('/literallyme/select_pack', data={'id': repo.find('Prompts').id})  # Hive Mind only
    host.post('/literallyme/update_settings', data=settings)
    assert state.wordpack.id == questions.id and state.rounds_per_player == 2
    assert state.skip_seen and 'name="skip_seen"' in host.get('/literallyme/lm-http').text

    repo.remember(questions.id, host_uid, ['where IS {name}?'])
    repo.remember(questions.id, third_uid, ['Who called {name}?'])
    with guest.websocket_connect('/ws/literallyme') as ws:
        ws.receive_text()  # initial board
        host.post('/literallyme/start_game')
        assert state.phase.value == 'writing'
        writing = ws.receive_text()
        assert state.question == 'What would {name} text?'
        assert f'What would {lobby.members[state.focus_uid].name} text?' in writing
        assert repo.seen_words(questions.id, guest_uid) == [state.question]
        assert repo.seen_words(questions.id, third_uid) == ['Who called {name}?']  # offline
        guest.post('/literallyme/restart_game')
        assert lobby.locked
        host.post('/literallyme/answer', data={'round_id': state.round_id, 'text': 'private-reply'})
        assert state.answers[lobby.host.uid] == 'private-reply'
        update = ws.receive_text()
        assert 'literallyme-status' in update and 'id="game"' not in update
        assert 'private-reply' not in update
        assert 'private-reply' not in spectator.get('/literallyme/lm-http').text
        watcher = next(m for m in lobby.members.values() if not m.is_player)
        assert not repo.seen_words(questions.id, watcher.uid)
        third.post('/literallyme/answer', data={'round_id': state.round_id, 'text': 'other-reply'})
        ws.receive_text()
        guest.post('/literallyme/answer', data={'round_id': state.round_id, 'text': 'guest-reply'})
        ballot = ws.receive_text()
        assert 'data-phase="voting"' in ballot
        assert 'private-reply' in ballot and 'other-reply' in ballot


def test_switching_back_clears_the_abandoned_match_but_keeps_seen_questions(table):
    lobby, players, _ = table
    host = players[lobby.host.uid]
    repo = DI.get(WordPackRepo)
    pack_id = lobby.state.wordpack.id
    host.post('/literallyme/update_settings', data={'rounds_per_player': 1, 'skip_seen': '1'})
    host.post('/literallyme/start_game')
    host.get('/literallyme/lm-http')
    question, old_round = lobby.state.question, lobby.state.round_id
    host.post('/literallyme/answer', data={'round_id': old_round, 'text': 'abandoned-reply'})
    assert lobby.state.answers

    host.post('/switch_game?game=whoami')
    assert lobby.current_game == 'whoami'
    page = host.post('/switch_game?game=literallyme').text
    assert 'data-phase="waiting"' in page and 'abandoned-reply' not in page
    assert not lobby.locked and not lobby.state.players
    assert repo.seen_words(pack_id, lobby.host.uid) == [question]

    for player in players.values(): player.post('/literallyme/play')
    host.post('/literallyme/start_game')
    assert lobby.state.question != question
    host.get('/literallyme/lm-http')
    assert set(repo.seen_words(pack_id, lobby.host.uid)) == {question, lobby.state.question}
    host.post('/literallyme/answer', data={'round_id': old_round, 'text': 'late-reply'})
    assert not lobby.state.answers


def test_host_reset_releases_the_seat_of_a_disconnected_player(table):
    lobby, players, _ = table
    host, guest, offline = players.values()
    with guest.websocket_connect('/ws/literallyme') as ws:
        ws.receive_text()
        host.post('/literallyme/start_game')
        assert 'data-phase="writing"' in ws.receive_text()
        assert len(lobby.state.players) == 3
        host.post('/literallyme/restart_game')
        assert not lobby.locked and lobby.state.phase.value == 'waiting'
        assert {players[m.uid] for m in lobby.members.values() if m.is_player} == {host, guest}
