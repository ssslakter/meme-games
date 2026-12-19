"""Wrong Chat is played on private screens. Check both reloads and live updates."""
from collections import Counter
from contextlib import ExitStack

from bs4 import BeautifulSoup
import pytest
from starlette.testclient import TestClient

from meme_games.core import DI
from meme_games.domain import GAME_REGISTRY, LobbyService
from meme_games.main import app

service = DI.get(LobbyService)
BROWSER = {'user-agent': 'Mozilla/5.0 Firefox'}
PLAYERS = ['lee', 'max', 'zoe', 'sam']


def new_game():
    assert 'wrongchat' in GAME_REGISTRY
    return GAME_REGISTRY['wrongchat'].new_state()


def test_deal_has_one_outsider_and_only_seated_players_receive_questions():
    game = new_game()
    assert not game.start(PLAYERS[:2])
    assert not game.start(PLAYERS + ['lee'])
    assert not game.start([str(i) for i in range(13)])
    assert game.start(PLAYERS)
    assert not game.start(PLAYERS)
    questions = Counter(game.question_for(uid) for uid in PLAYERS)
    assert sorted(questions.values()) == [1, 3]
    assert all(questions) and questions[game.question_for(game.outsider)] == 1
    assert game.question_for('watcher') is None


def answer_all(game):
    for uid in PLAYERS:
        assert game.answer(uid, f'from {uid}', game.round_id)
    return [uid for uid in PLAYERS if uid != game.outsider]


def test_only_one_valid_answer_and_one_secret_ballot_per_player_per_round():
    game = new_game()
    assert game.start(PLAYERS)
    token = game.round_id
    assert not game.answer('watcher', 'hello', token)
    assert not game.answer('lee', '   ', token)
    assert not game.answer('lee', 'x' * 161, token)
    assert not game.vote('lee', 'sam', token)
    assert game.answer('lee', '  a  reply ', token)
    assert not game.answer('lee', 'overwrite', token)
    assert game.answers == {'lee': 'a reply'}
    assert not game.next_round(token)
    for uid in PLAYERS[1:]:
        assert game.answer(uid, 'same reply', token)
    assert not game.answer('max', 'change after seeing replies', token)
    assert not game.vote('watcher', 'lee', token)
    assert not game.vote('lee', 'watcher', token)
    assert not game.vote('lee', 'lee', token)
    assert game.vote('lee', 'sam', token)
    assert not game.vote('lee', 'max', token)
    assert game.votes == {'lee': 'sam'}
    assert not game.next_round(token)


def test_correct_guesses_score_once_and_a_tied_outsider_escapes():
    game = new_game()
    assert game.start(PLAYERS, 2)
    a, b, c = answer_all(game)
    odd, token = game.outsider, game.round_id
    for uid, target in [(a, odd), (b, odd), (odd, a)]:
        assert game.vote(uid, target, token)
    assert not any(game.scores.values())
    assert not game.caught and not game.points()
    assert game.vote(c, a, token)  # two votes each
    assert game.scores == {a: 1, b: 1, c: 0, odd: 2}
    assert not game.caught and not game.finished
    assert not game.vote(c, odd, token)
    assert game.next_round(token)
    assert not game.answers and not game.votes
    assert not game.answer(a, 'last round', token)
    x, y, z = answer_all(game)
    assert not game.vote(x, y, token)
    for uid in (x, y, z):
        assert game.vote(uid, game.outsider, game.round_id)
    assert game.vote(game.outsider, x, game.round_id)
    assert game.caught and game.finished
    assert game.points() == {x: 1, y: 1, z: 1, game.outsider: 0}
    assert sum(game.scores.values()) == 7
    assert not game.next_round(game.round_id)
    game.restart()
    assert not game.scores and not game.answers and not game.votes
    assert game.question_for(a) is None
    assert game.start(PLAYERS)
    assert not game.answer(a, 'previous match', token)


def test_unique_lead_catches_outsider_even_without_absolute_majority():
    game = new_game()
    assert game.start(PLAYERS, 1)
    a, b, c = answer_all(game)
    odd = game.outsider
    for uid, target in [(a, odd), (b, odd), (c, a), (odd, b)]:
        assert game.vote(uid, target, game.round_id)
    assert game.caught and game.scores == {a: 1, b: 1, c: 0, odd: 0}
    assert set(game.winners()) == {a, b}


def test_deck_has_no_repeats_and_rejects_bad_match_lengths():
    from meme_games.apps.wrongchat.domain import PackError, pack_pairs

    game = new_game()
    assert not game.start(PLAYERS, 0)
    limit = len(pack_pairs(game.pack))
    assert limit > 10
    with pytest.raises(PackError, match=f'at most {limit}'):
        game.start(PLAYERS, limit + 1)
    assert game.start(PLAYERS, limit)
    seen = set()
    for i in range(limit):
        prompts = {game.question_for(uid) for uid in PLAYERS}
        assert seen.isdisjoint(prompts)
        seen.update(prompts)
        answer_all(game)
        for voter, target in zip(PLAYERS, PLAYERS[1:] + PLAYERS[:1]):
            assert game.vote(voter, target, game.round_id)
        assert game.next_round(game.round_id) == (i + 1 < limit)
    assert game.finished


def test_saved_lobby_keeps_its_private_deal_until_a_player_leaves():
    from meme_games.domain import Lobby
    lobby = Lobby()
    game = lobby.play_game('wrongchat')
    assert game.start(PLAYERS)
    assert game.answer('lee', 'quiet', game.round_id)
    copy = Lobby(current_game='wrongchat', states_json=lobby.dump_states())
    copy.load_states()
    assert copy.state.answers == {'lee': 'quiet'}
    assert copy.state.question_for('lee') == game.question_for('lee')
    assert not copy.state.answer('lee', 'again', game.round_id)
    copy.remove_member('max')
    assert not copy.state.scores and not copy.state.answers


def test_wrongchat_can_be_found_started_and_shared_without_creating_bot_lobbies():
    with TestClient(app, headers=BROWSER) as client:
        home = BeautifulSoup(client.get('/').text, 'html.parser')
        card = home.select_one('[data-ui="game-card"][href="/wrongchat/"]')
        assert card and 'Wrong Chat' in card.text
        assert 'og:title' in client.get('/wrongchat/botroom', headers={'user-agent': 'Discordbot'}).text
        assert 'botroom' not in service.lobbies
        page = client.get('/wrongchat/?allow_agents=1')
        assert page.status_code == 200 and 'data-page="wrongchat"' in page.text
        assert 'id="game-rules"' in page.text
        assert service.lobbies[page.url.path.split('/')[-1]].allow_agents


@pytest.fixture
def room():
    with ExitStack() as stack:
        clients = [stack.enter_context(TestClient(app, headers=BROWSER, client=(f'10.8.1.{i}', 1)))
                   for i in range(5)]
        url = '/wrongchat/checkchat'
        for i, client in enumerate(clients):
            assert client.get(url).status_code == 200
            client.put('/me/name', data={'name': f'player{i}'})
            if i < 4: client.post('/wrongchat/actions/play')
        lobby = service.lobbies['checkchat']
        try:
            yield lobby, clients, url
        finally:
            service.delete_lobby(lobby.id)


@pytest.mark.parametrize('caught', [True, False])
def test_three_player_match_with_a_majority_or_three_way_tie(room, caught):
    lobby, clients, url = room
    host = clients[0]
    clients[3].post('/lobby/spectate')
    page = BeautifulSoup(host.get(url).text, 'html.parser')
    assert not page.select_one('[data-ui="wrongchat-start"]').has_attr('disabled')
    host.post('/wrongchat/actions/start_game', data={'rounds': 1})
    game = lobby.state
    assert len(game.scores) == 3
    odd = game.outsider
    a, b = [uid for uid in game.scores if uid != odd]
    assert game.question_for(a) == game.question_for(b) != game.question_for(odd)
    seats = {m.uid: client for m, client in zip(lobby.sorted_members(), clients) if m.is_player}
    for client in seats.values():
        client.post('/wrongchat/actions/answer', data={'round_id': game.round_id, 'text': 'What a surprise!'})
    for voter, target in [(odd, a), (b, odd), (a, odd if caught else b)]:
        seats[voter].post('/wrongchat/actions/vote', data={'round_id': game.round_id, 'target': target})
    assert game.finished and game.caught == caught and not lobby.locked
    assert game.scores == ({a: 1, b: 1, odd: 0} if caught else {a: 0, b: 1, odd: 2})


def test_host_can_start_more_than_ten_rounds_up_to_deck_size(room):
    from meme_games.apps.wrongchat.domain import pack_pairs

    lobby, (host, guest, *_), url = room
    limit = len(pack_pairs(lobby.state.pack))

    def rounds_input(client):
        return BeautifulSoup(client.get(url).text, 'html.parser').select_one('#wc-rounds')

    assert rounds_input(host)['max'] == str(limit)
    host.post('/wrongchat/actions/rounds', data={'rounds': limit})
    assert lobby.state.total_rounds == limit
    assert rounds_input(guest)['value'] == str(limit)
    host.post('/wrongchat/actions/rounds', data={'rounds': limit + 1})
    assert lobby.state.total_rounds == limit
    host.post('/wrongchat/actions/start_game', data={'rounds': limit + 1})
    assert not lobby.locked
    host.post('/wrongchat/actions/start_game', data={'rounds': limit})
    assert lobby.locked
    assert f'Round 1 of {limit}' in host.get(url).text


def test_seats_host_controls_and_switching_out_of_a_private_round(room):
    lobby, (host, guest, _, _, watcher), url = room
    assert sum(m.is_player for m in lobby.members.values()) == 4
    guest.post('/wrongchat/actions/start_game')
    assert not lobby.locked
    host.post('/wrongchat/actions/start_game', data={'rounds': 2})
    assert lobby.locked and lobby.state.total_rounds == 2
    token = lobby.state.round_id
    watcher.post('/wrongchat/actions/play')
    watcher.post('/wrongchat/actions/answer', data={'round_id': token, 'text': 'leak'})
    guest.post('/wrongchat/actions/restart_game', data={'round_id': token})
    assert not lobby.state.answers and lobby.locked
    assert sum(m.is_player for m in lobby.members.values()) == 4
    host.post('/switch_game?game=alias')
    assert guest.post('/wrongchat/actions/answer', data={'round_id': token, 'text': 'late'}).status_code == 409
    response = host.post('/switch_game?game=wrongchat')
    assert response.url.path == url and not lobby.locked and not lobby.state.scores
    assert 'data-phase="waiting"' in response.text


def test_private_replies_voting_and_results_across_sessions_and_websockets(room):
    lobby, clients, url = room
    host, guest, third, fourth, watcher = clients
    players = list(lobby.sorted_members())[:4]
    state = lobby.state
    with watcher.websocket_connect('/ws/wrongchat') as socket:
        socket.receive_text()
        host.post('/wrongchat/actions/start_game', data={'rounds': 1})
        deal = socket.receive_text()
        assert 'data-phase="writing"' in deal
        assert state.question not in deal and state.other_question not in deal
        token = state.round_id
        for client, player in zip(clients, players):
            page = BeautifulSoup(client.get(url).text, 'html.parser')
            question = state.question_for(player.uid)
            hidden = state.question if question == state.other_question else state.other_question
            assert question in page.text and hidden not in page.text
            assert page.select_one('input[name=round_id]')['value'] == token
            assert not page.select('[data-outsider]')
        host.post('/wrongchat/actions/answer', data={'round_id': token, 'text': 'hush <script>bad()</script>'})
        update = socket.receive_text()
        assert 'id="wrongchat-progress"' in update and 'id="game"' not in update and 'hush' not in update
        assert 'hush' not in guest.get(url).text
        assert 'hush' in host.get(url).text
        for client in (guest, third, fourth):
            client.post('/wrongchat/actions/answer', data={'round_id': token, 'text': 'also funny'})
            update = socket.receive_text()
        assert 'data-phase="voting"' in update and 'hush' in update
        assert '<script>bad()' not in update
        assert state.question not in update and state.other_question not in update
        assert 'name="target"' not in update
        for i, (client, player) in enumerate(zip(clients, players)):
            page = BeautifulSoup(client.get(url).text, 'html.parser')
            assert {el['value'] for el in page.select('input[name=target]')} == set(state.scores) - {player.uid}
            assert not page.select('[data-outsider], [data-vote-count]')
            target = players[(i + 1) % 4].uid
            client.post('/wrongchat/actions/vote', data={'round_id': token, 'target': target})
            update = socket.receive_text()
            if i < 3:
                assert 'id="game"' not in update
                assert 'name="target"' not in client.get(url).text
        assert state.finished and not lobby.locked
        reveal = BeautifulSoup(update, 'html.parser')
        assert state.question in reveal.text and state.other_question in reveal.text
        assert len(reveal.select('[data-outsider="true"]')) == 1
        assert len(reveal.select('[data-vote-count="1"]')) == 4
        assert lobby.members[state.outsider].name in reveal.select_one('[data-ui="wrongchat-result"]').text
        host.post('/wrongchat/actions/restart_game', data={'round_id': token})
        assert 'data-phase="waiting"' in socket.receive_text()
        assert not state.scores and not lobby.locked


def test_host_can_start_over_without_waiting_for_a_disconnected_player(room):
    lobby, (host, guest, _, _, _), _ = room
    seated = list(lobby.sorted_members())
    with guest.websocket_connect('/ws/wrongchat') as socket:
        socket.receive_text()
        host.post('/wrongchat/actions/start_game')
        socket.receive_text()
        token = lobby.state.round_id
        host.post('/wrongchat/actions/restart_game', data={'round_id': 'old-round'})
        assert lobby.locked and lobby.state.round_id == token
        host.post('/wrongchat/actions/restart_game', data={'round_id': token})
        assert 'id="spectators-panel"' in socket.receive_text()
        assert not lobby.locked
        assert seated[0].is_player and seated[1].is_player
        assert not seated[2].is_player and not seated[3].is_player


def test_default_question_pack_and_legacy_lobbies():
    from meme_games.apps.word_packs import WordPackRepo
    from meme_games.apps.wrongchat.domain import WrongChatState, parse_pairs

    repo = DI.get(WordPackRepo)
    pack = repo.find('Wrong Chat')
    assert pack and len(parse_pairs(pack.words_)) == 36
    repo.init_defaults()
    assert repo.find('Wrong Chat').id == pack.id
    game = WrongChatState.from_dict({'phase': 'waiting'})
    assert game.pack.id == pack.id
    assert game.start(PLAYERS)


@pytest.mark.parametrize('bad', ['one', 'a | ', '| b', 'a|b|c', 'same | SAME', 'B | a'])
def test_bad_pair_reports_original_line_number(bad):
    from meme_games.apps.wrongchat.domain import parse_pairs

    with pytest.raises(ValueError, match='Line 3'):
        parse_pairs('a | b\n\n' + bad)


def test_missing_or_empty_pack_cannot_replace_the_default_or_start_a_game():
    from meme_games.apps.wrongchat.domain import PackError, parse_pairs

    with pytest.raises(ValueError, match='empty'):
        parse_pairs(' \n')
    game = new_game()
    with pytest.raises(PackError, match='unavailable'):
        game.select_pack('deleted-pack')
    assert not game.pack_id
    game.pack_id = 'deleted-pack'
    with pytest.raises(PackError, match='unavailable'):
        game.start(PLAYERS)
    assert not game.scores


def test_host_selects_a_shared_pack_and_the_deal_survives_edits(room):
    from meme_games.apps.word_packs import WordPackRepo
    from meme_games.domain import Lobby

    lobby, (host, guest, _, _, watcher), url = room
    repo = DI.get(WordPackRepo)
    key = 'wc-test-pack'
    select = '/wrongchat/actions/select_pack'
    start = '/wrongchat/actions/start_game'

    def save(words):
        response = host.post('/word_packs/save', data={'id': key, 'name': 'Viajes', 'words': words})
        assert response.status_code == 200

    try:
        save('A | B\nmissing separator')
        host.post(select, data={'id': key})
        assert not lobby.state.pack_id
        save(' ¿Tren? | ¿Avión? \n\n¿Mar?|¿Montaña?')
        picker = host.get('/wrongchat/actions/packs').text
        assert 'Viajes' in picker and '2 pairs' in picker and '¿Tren?' not in picker
        assert 'Viajes' not in guest.get('/wrongchat/actions/packs').text
        guest.post(select, data={'id': key})
        assert not lobby.state.pack_id
        host.post(select, data={'id': key})
        assert lobby.state.pack_id == key
        field = BeautifulSoup(host.get(url).text, 'html.parser').select_one('#wc-rounds')
        assert field['max'] == field['value'] == '2'
        assert 'Viajes' in guest.get(url).text
        host.post(start, data={'rounds': 3})
        assert not lobby.locked and not lobby.state.scores
        save('A | B\nmissing separator')
        assert 'Line 2' in host.get('/wrongchat/actions/packs').text
        host.post(start, data={'rounds': 1})
        assert not lobby.locked
        save(' ¿Tren? | ¿Avión? \n\n¿Mar?|¿Montaña?')
        host.post(start, data={'rounds': 2})
        game = lobby.state
        assert lobby.locked
        assert {frozenset(pair) for pair in [*game.deck, (game.question, game.other_question)]} == {
            frozenset(['¿Tren?', '¿Avión?']), frozenset(['¿Mar?', '¿Montaña?'])}
        assert game.question not in watcher.get(url).text
        host.post(select, data={'id': repo.find('Wrong Chat').id})
        assert game.pack_id == key
        repo.delete(key)
        restored = Lobby(current_game='wrongchat', states_json=lobby.dump_states())
        restored.load_states()
        assert restored.state.pack_id == key
        assert list(restored.state.deck[0]) == list(game.deck[0])
        assert restored.state.question == game.question
        host.post('/wrongchat/actions/restart_game', data={'round_id': game.round_id})
        assert game.pack_id == key and 'unavailable' in host.get(url).text
        host.post(start, data={'rounds': 1})
        assert not lobby.locked
        host.post(select, data={'id': repo.find('Wrong Chat').id})
        assert game.pack.name == 'Wrong Chat'
    finally:
        if repo.get_by_id(key): repo.delete(key)


def test_wrongchat_history_follows_private_questions_then_public_reveal(room):
    from meme_games.apps.word_packs import WordPackRepo
    lobby, clients, url = room
    repo = DI.get(WordPackRepo)
    state = lobby.state
    host = clients[0]
    members = list(lobby.sorted_members())
    host.post('/wrongchat/actions/start_game', data={'rounds': 2})
    pack_id = state.pack.id
    token = state.round_id
    for player, client in zip(members, clients):
        client.get(url)
        seen = repo.seen_words(pack_id, player.uid)
        assert seen == ([state.question_for(player.uid)] if player.is_player else [])
        if player.is_player:
            client.post('/wrongchat/actions/answer', data={'round_id': token, 'text': 'ok'})
    for i, client in enumerate(clients[:4]):
        client.get(url)
        assert repo.seen_words(pack_id, members[i].uid) == [state.question_for(members[i].uid)]
        client.post('/wrongchat/actions/vote', data={'round_id': token, 'target': members[(i + 1) % 4].uid})
    for player, client in zip(members, clients):
        client.get(url)
        assert set(repo.seen_words(pack_id, player.uid)) == (
            {state.question, state.other_question} if player.is_player else set())
    host.post('/word_packs/clear_history', data={'id': pack_id})
    host.get(url)
    assert not repo.seen_words(pack_id, lobby.host.uid), 'redraw must not undo cleanup'


def test_wrongchat_skip_seen_counts_only_playable_pairs_and_checks_again_at_start(room):
    from meme_games.apps.word_packs import WordPackRepo, WordPack
    from meme_games.domain import Lobby
    lobby, (host, guest, *rest), url = room
    repo = DI.get(WordPackRepo)
    pack = repo.upsert(WordPack(words_=['A | B', 'C | D', 'B | E', 'F | G']))
    try:
        members = list(lobby.sorted_members())
        repo.remember(pack.id, members[1].uid, ['b'])
        repo.remember(pack.id, members[-1].uid, ['C'])
        host.post('/wrongchat/actions/select_pack', data={'id': pack.id})
        toggle = '/wrongchat/actions/skip_seen'
        guest.post(toggle, data={'skip_seen': '1'})
        assert not lobby.state.skip_seen
        host.post(toggle, data={'skip_seen': '1'})
        field = BeautifulSoup(host.get(url).text, 'html.parser').select_one('#wc-rounds')
        assert field['max'] == field['value'] == '2'
        repo.remember(pack.id, lobby.host.uid, ['F'])
        host.post('/wrongchat/actions/start_game', data={'rounds': 2})
        assert not lobby.locked
        host.post('/wrongchat/actions/start_game', data={'rounds': 1})
        assert {lobby.state.question, lobby.state.other_question} == {'C', 'D'}
        host.post(toggle)
        assert lobby.state.skip_seen
        restored = Lobby(current_game='wrongchat', states_json=lobby.dump_states())
        restored.load_states()
        assert restored.state.skip_seen and restored.state.views.pack_id == pack.id
    finally:
        repo.delete(pack.id)
