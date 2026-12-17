"""Hive Mind: word lists, what agrees with what, the clock, and who gets to see it."""
import asyncio

from fasthtml.common import to_xml
from starlette.testclient import TestClient

from meme_games.apps.hivemind.actions import ActionRejected, hivemind_actions
from meme_games.apps.hivemind.components import AnswerArea, Game, HiveMindSettings, RevealBoard
from meme_games.apps.hivemind.domain import (ANSWERS_PER_ROUND, ANSWER_MAX, DEFAULT_ROUNDS,
                                            DEFAULT_SECONDS, HIVEMIND, HiveMindState, HivePhase,
                                            normalize_answer)
from meme_games.apps.word_packs.domain import WordPack, WordPackRepo
from meme_games.core import DI
from meme_games.domain import LobbyService
from meme_games.domain.user import UserManager
from meme_games.main import app

service = DI.get(LobbyService)
um = DI.get(UserManager)
BROWSER = {'user-agent': 'Mozilla/5.0 Firefox'}


def _game(id, players=3, rounds=DEFAULT_ROUNDS, seconds=None):
    """`seconds=None` keeps the domain default clock; pass 0 for no clock at all."""
    host = um.create(name=f'host-{id}')
    lobby = service.create_lobby(host, id, HIVEMIND)
    members = [lobby.get_member(host.uid)]
    for index in range(players - 1):
        members.append(lobby.create_member(um.create(name=f'p{index}-{id}')))
    for member in members: member.play()
    lobby.state.total_rounds = rounds
    if seconds is not None: lobby.state.seconds = seconds
    return lobby, members


def _write(state: HiveMindState, member, words):
    for index, word in enumerate(words): assert state.set_word(member.uid, index, word)


def _playing(id, lists, players=3, rounds=DEFAULT_ROUNDS, seconds=None):
    """A lobby with one round open and the players' lists written, by position."""
    lobby, members = _game(id, players, rounds, seconds)
    state: HiveMindState = lobby.state
    assert state.start([member.uid for member in members])
    for index, words in lists.items(): _write(state, members[index], words)
    return lobby, members, state


#---------------------------------#
#------------- Scoring -----------#
#---------------------------------#

def test_every_word_somebody_else_wrote_scores_a_point():
    lobby, members, state = _playing('hive-score', {0: ['Pizza!', 'cheese', 'basil'],
                                                    1: ['  pizza ', 'cheese', 'oregano'],
                                                    2: ['pineapple', 'cheese']})
    assert state.reveal()

    assert state.score(members[0].uid) == 2, 'pizza and cheese'
    assert state.score(members[1].uid) == 2
    assert state.score(members[2].uid) == 1, 'cheese only - pineapple and the rest are loners'
    played = state.last()
    assert played.matches()['cheese'] == sorted(member.uid for member in members)
    assert played.points() == {members[0].uid: 2, members[1].uid: 2, members[2].uid: 1}


def test_a_word_one_player_repeats_neither_scores_nor_matches():
    _, members, state = _playing('hive-dup', {0: ['pizza', 'pizza'], 1: ['sushi']})
    state.reveal()
    assert state.score(members[0].uid) == 0, 'nobody else wrote it, however many cells it fills'
    assert state.last().matches() == {}


def test_normalize_answer_ignores_case_spacing_and_trailing_punctuation():
    assert normalize_answer('  New   YORK! ') == 'new york'
    assert normalize_answer('Так') == normalize_answer('так')
    assert normalize_answer('  ') == ''


def test_revealing_empties_the_open_round():
    _, members, state = _playing('hive-leak', {0: ['pizza'], 1: ['pizza']})
    assert state.reveal()
    assert state.answers == {} and state.ready == set(), 'the reveal is the only record now'
    assert state.last().words(members[0].uid) == ['pizza']


def test_a_player_who_leaves_is_dropped_from_the_rounds_they_played():
    _, members, state = _playing('hive-leave', {0: ['pizza'], 1: ['pizza']})
    state.reveal()
    state.remove_player(members[1].uid)
    assert members[1].uid not in state.last().answers
    assert state.totals().get(members[1].uid) is None


#-------------------------------#
#------------- Rounds ----------#
#-------------------------------#

def test_rounds_run_out_and_a_short_deck_is_shuffled_again(monkeypatch):
    calls = []
    def shuffle(items):
        calls.append(list(items))
        if len(calls) == 1: items.reverse()
    monkeypatch.setattr('meme_games.apps.hivemind.domain.random.shuffle', shuffle)
    state = HiveMindState(wordpack=WordPack(name='Two', words_='one\ntwo'), seconds=0)
    assert state.set_total_rounds(3)
    assert state.start(['a', 'b'])
    questions = []
    for _ in range(3):
        questions.append(state.question)
        state.set_word('a', 0, 'shared'), state.set_word('b', 0, 'shared')
        assert state.reveal()
        state.next_round()
    assert questions == ['two', 'one', 'one'], 'shuffled, then shuffled again at the end of the deck'
    assert len(calls) == 2
    assert state.finished and not state.next_round()
    assert state.score('a') == 3


def test_a_game_needs_two_players_and_a_deck_and_cells_are_bounded():
    state = HiveMindState(seconds=0)
    assert not state.can_start(['a']), 'one player has nobody to agree with'
    assert state.can_start(['a', 'b'])
    assert not HiveMindState(wordpack=None).can_start(['a', 'b'])
    assert not HiveMindState(wordpack=WordPack(name='Empty')).can_start(['a', 'b'])
    assert not state.reveal(), 'nothing to reveal before the game starts'

    assert state.start(['a', 'b'])
    assert not state.set_word('a', ANSWERS_PER_ROUND, 'one cell too far')
    assert not state.set_word('a', -1, 'no such cell')
    assert not state.set_word('a', 0, 'x' * (ANSWER_MAX + 1))
    assert state.set_word('a', 3, 'pizza'), 'any cell can be used'
    assert state.words('a') == ['pizza']
    assert state.set_word('a', 3, ''), 'a cell can be emptied again'
    assert state.words('a') == []


def test_being_done_is_what_closes_a_round():
    state = HiveMindState(seconds=0)
    state.start(['a', 'b'])
    assert state.set_ready('a') and state.phase == HivePhase.WRITING
    assert not state.set_word('a', 0, 'late'), 'a player who is done cannot keep writing'
    assert state.set_ready('a', False), 'but can take it back to keep writing'
    assert state.set_word('a', 0, 'pizza')
    assert state.set_ready('a') and state.phase == HivePhase.WRITING
    assert state.set_ready('b') and state.phase == HivePhase.REVEAL
    assert not state.all_ready(['a', 'b'])


def test_the_clock_is_armed_by_the_hosts_seconds_and_stopped_when_the_round_closes():
    state = HiveMindState(seconds=45)
    state.start(['a', 'b'])
    assert state.timer.total == 45 and not state.timer.stop_.is_set(), 'the clock is running'

    assert state.timeout() and state.phase == HivePhase.REVEAL
    assert state.timer.stop_.is_set(), 'a closed round leaves no clock running'


def test_no_seconds_means_no_clock_at_all():
    state = HiveMindState(seconds=0)
    state.start(['a', 'b'])
    assert state.timer.stop_.is_set()
    state.reveal()
    assert state.next_round() and state.timer.stop_.is_set()


def test_editing_a_word_after_the_reveal_re_decides_the_score():
    _, members, state = _playing('hive-edit', {0: ['pepperoni pizza'], 1: ['pizza']})
    state.reveal()
    assert state.score(members[0].uid) == 0

    assert state.edit_word(members[0].uid, 0, 'Pizza!'), 'its author can reword it'
    assert state.score(members[0].uid) == 1 and state.score(members[1].uid) == 1
    assert not state.edit_word(members[0].uid, 7, 'no such cell')
    assert not state.edit_word(members[0].uid, 0, 'x' * (ANSWER_MAX + 1))


#-------------------------------#
#----------- The board ---------#
#-------------------------------#

def test_the_open_round_never_shows_another_players_words():
    lobby, members, state = _playing('hive-secret', {1: ['truffle oil', 'basil']})

    markup = to_xml(Game(members[0], lobby))
    assert 'truffle oil' not in markup and 'basil' not in markup
    assert markup.count('data-ui="hivemind-cell"') == ANSWERS_PER_ROUND
    assert 'name="text"' in markup and 'set_word?index=0' in markup, 'the first cell saves itself, without Done'
    assert 'write what others will' in markup, 'the round says whether to match'
    assert 'data-ui="hivemind-word"' not in markup, 'words only go on the board after a reveal'
    assert 'data-ui="hivemind-join"' not in markup, 'joining is over once the round has started'

    assert AnswerArea(members[0], lobby) is not None
    assert AnswerArea(um.create(name='watcher-hive-secret'), lobby) is None


def test_a_spectator_gets_the_join_card_instead_of_cells():
    lobby, _ = _game('hive-spectator', players=2)
    markup = to_xml(Game(um.create(name='watcher-hive-spectator'), lobby))
    assert 'data-ui="hivemind-cell"' not in markup
    assert 'data-ui="hivemind-join"' in markup


def test_the_reveal_marks_agreed_words_and_only_their_author_may_edit_them():
    lobby, members, state = _playing('hive-reveal', {0: ['pizza', 'basil'], 1: ['pizza'],
                                                     2: ['sushi']})
    state.reveal()

    host_view = to_xml(RevealBoard(members[0], lobby)), 'the host may rewrite every word'
    markup = host_view[0]
    assert markup.count('data-ui="hivemind-word"') == ANSWERS_PER_ROUND * 3, 'six cells each, empties included'
    assert markup.count('data-matched="true"') == 2 and markup.count('data-matched="false"') == 16
    assert 'readonly' not in markup
    assert 'pizza' in markup

    other_player = to_xml(RevealBoard(members[1], lobby))
    assert other_player.count('readonly') == ANSWERS_PER_ROUND * 2, 'a player may only rewrite their own row'


def test_the_winner_is_named_only_once_the_last_round_is_revealed():
    lobby, members, state = _playing('hive-winner', {0: ['pizza'], 1: ['pizza'], 2: ['sushi']},
                                     rounds=2)
    state.reveal()
    assert not state.finished
    assert 'data-ui="hivemind-result"' not in to_xml(Game(members[0], lobby))

    assert state.next_round()
    for member in members: _write(state, member, ['x'])
    state.reveal()
    assert state.finished and not state.next_round()

    markup = to_xml(Game(members[0], lobby))
    assert markup.count('data-winner="true"') == 2
    assert 'host-hive-winner and p0-hive-winner tie!' in markup

    state.edit_word(members[0].uid, 0, 'unique')
    revised = to_xml(Game(members[0], lobby))
    assert 'p0-hive-winner wins!' in revised
    assert 'tie!' not in revised


def test_clearing_a_cell_keeps_all_six():
    _, members, state = _playing('hive-six', {0: ['pizza'], 1: ['pizza']})
    state.reveal()
    uid = members[0].uid
    assert len(state.last().answers[uid]) == ANSWERS_PER_ROUND
    assert state.edit_word(uid, 0, '')
    assert len(state.last().answers[uid]) == ANSWERS_PER_ROUND
    assert state.edit_word(uid, 5, 'basil'), 'an empty cell can be filled during calibration'
    assert state.last().answers[uid][5] == 'basil'


def test_enabled_kinds_cycle_same_different_then_topics(monkeypatch):
    def shuffle(items): items.reverse()
    monkeypatch.setattr('meme_games.apps.hivemind.domain.random.shuffle', shuffle)
    topics = [f't{i}' for i in range(6)]
    state = HiveMindState(wordpack=WordPack(name='Qs', words_='one\ntwo\nthree'),
                          topicpack=WordPack(name='Ts', words_='\n'.join(topics)), seconds=0)
    assert state.set_kinds(True, True, True) and state.set_total_rounds(3)
    assert not state.set_kinds(False, False, False), 'a match needs a round type'
    assert state.start(['a', 'b']) and state.round_kind() == 'same'
    assert state.question == 'three' and state.round_topics == []
    state.set_word('a', 0, 'pizza'), state.set_word('a', 1, 'basil')
    state.set_word('b', 0, 'pizza')
    state.reveal()
    assert state.score('a') == 1 and state.score('b') == 1, 'only the shared word pays'

    assert state.next_round() and state.round_kind() == 'different' and state.question == 'two'
    state.set_word('a', 0, 'pizza'), state.set_word('a', 1, 'basil')
    state.set_word('b', 0, 'pizza')
    state.reveal()
    assert state.score('a') == 2, 'basil was theirs alone on the different round'
    assert state.score('b') == 1, 'pizza was shared, so it paid nothing the second time'

    assert state.next_round() and state.round_kind() == 'topics' and state.question == ''
    assert state.round_topics == list(reversed(topics))
    state.set_word('a', 0, 'pepperoni'), state.set_word('a', 1, 'basil')
    state.set_word('b', 1, 'basil'), state.set_word('b', 2, 'pepperoni')
    state.reveal()
    assert state.score('a') == 3 and state.score('b') == 2, 'pepperoni on another topic is not a match'
    assert state.last().kind == 'topics'


def test_topics_take_six_lines_from_one_shuffle(monkeypatch):
    calls = []
    def shuffle(items):
        calls.append(list(items))
        items.reverse()
    monkeypatch.setattr('meme_games.apps.hivemind.domain.random.shuffle', shuffle)
    lines = [f't{i}' for i in range(12)]
    state = HiveMindState(topicpack=WordPack(name='Ts', words_='\n'.join(lines)), seconds=0)
    assert state.set_kinds(False, False, True) and state.set_total_rounds(2)
    assert state.start(['a', 'b'])
    first = list(state.round_topics)
    state.reveal()
    assert state.next_round()
    second = list(state.round_topics)
    assert first == [f't{i}' for i in range(11, 5, -1)]
    assert second == [f't{i}' for i in range(5, -1, -1)]
    assert set(first).isdisjoint(second)
    assert calls == [lines], 'the topic deck is shuffled once, then cut into sixes'

    short = HiveMindState(topicpack=WordPack(name='Short', words_='only\ntwo'), seconds=0)
    assert short.set_kinds(False, False, True)
    assert not short.can_start(['a', 'b']), 'six topics a round needs six lines'


def test_someone_finishing_updates_the_count_and_not_the_cells():
    from meme_games.apps.hivemind.routes import render_hivemind
    lobby, members, state = _playing('hive-race', {0: ['pizza'], 1: ['basil']}, players=3)
    state.set_ready(members[2].uid)
    markup = to_xml(render_hivemind({'status'}, members[0], lobby))
    assert '1 of 3 done' in markup
    assert 'data-ui="hivemind-cell"' not in markup and 'basil' not in markup

    state.set_ready(members[0].uid), state.set_ready(members[1].uid)
    revealed = to_xml(render_hivemind({'status'}, members[0], lobby))
    assert 'data-ui="hivemind-word"' in revealed, 'the last ready closes the round for everyone'

    state.edit_word(members[0].uid, 0, 'Pizza!')
    sync = to_xml(render_hivemind({'edit'}, members[1], lobby))
    assert 'hive-sync' in sync and 'id="game"' not in sync
    assert 'Pizza!' in sync


def test_the_scoreboard_and_chat_ride_on_the_left_of_the_board():
    lobby, members, state = _playing('hive-layout', {0: ['pizza']})
    markup = to_xml(Game(members[0], lobby))
    assert 'lg:grid-cols-[20rem_minmax(0,1fr)]' in markup
    assert markup.index('hivemind-scoreboard') < markup.index('chat-panel') < markup.index('hivemind-question')
    assert markup.count('data-ui="avatar"') == 3, 'each seated player has a face on the scoreboard'


def test_everyone_sees_settings_and_only_the_host_can_edit_them():
    lobby, members = _game('hive-settings', players=2)
    markup = to_xml(HiveMindSettings(members[0], lobby))
    guest = to_xml(HiveMindSettings(members[1], lobby))
    assert f'value="{DEFAULT_SECONDS}"' in guest and 'disabled' in guest
    assert 'hx-post' not in guest and 'New game' not in guest
    assert 'Prompts' in markup and 'data-ui="hivemind-deck"' in markup
    assert 'Topics' in markup and 'data-ui="hivemind-topic-deck"' in markup
    assert f'value="{DEFAULT_SECONDS}"' in markup, 'the clock is a host setting'
    assert 'hive-same' in markup and 'hive-different' in markup and 'hive-topics' in markup
    assert 'write what nobody else will' in markup and 'hx-trigger="change, submit"' in markup

    lobby.state.set_kinds(True, True, False)
    assert lobby.state.start([member.uid for member in members])
    playing = to_xml(HiveMindSettings(members[0], lobby))
    assert 'name="different"' in playing and 'checked' in playing, 'the tick survives the match'
    assert 'disabled' in playing, 'a round being written keeps the settings it opened with'

    lobby.state.reveal()
    between = to_xml(HiveMindSettings(members[0], lobby))
    assert 'disabled' not in between, 'between rounds the host can change the next one'


def test_settings_changed_between_rounds_apply_to_the_next_one():
    lobby, members, state = _playing('hive-between', {0: ['pizza'], 1: ['pizza']}, players=2, rounds=3)

    async def change(**kwargs):
        await hivemind_actions.update_settings(lobby, members[0], **kwargs)

    try:
        asyncio.run(change(total_rounds=4, seconds=45, same=True, different=True, topics=True))
        raise AssertionError('an open round keeps the settings it started with')
    except ActionRejected:
        pass
    assert state.total_rounds == 3 and not state.topics

    state.reveal()
    asyncio.run(change(total_rounds=4, seconds=45, same=True, different=False, topics=True))
    assert state.total_rounds == 4 and state.seconds == 45 and state.topics and not state.different
    assert state.next_round() and state.round_kind() == 'topics'
    assert state.phase == HivePhase.WRITING and state.timer.total == 45


#------------------------------#
#------------ Routes ----------#
#------------------------------#

def _client(ip): return TestClient(app, client=(ip, 1), raise_server_exceptions=False)


def _join(client, lobby_id, uid=None):
    client.get(f'/hivemind/{lobby_id}', headers=BROWSER)
    client.post('/hivemind/play', headers=BROWSER)


def test_the_socket_delivers_a_round_to_the_other_player():
    with _client('172.20.0.21') as host, _client('172.20.0.22') as guest:
        _join(host, 'hive-ws'), _join(guest, 'hive-ws')
        with guest.websocket_connect('/ws/hivemind') as ws:
            ws.receive_text()
            host.post('/hivemind/start_game', headers=BROWSER)
            update = ws.receive_text()
        assert 'data-phase="writing"' in update
        assert 'write what others will' in update


def test_a_full_game_over_http():
    with _client('172.20.0.1') as host, _client('172.20.0.2') as guest:
        _join(host, 'hive-http'), _join(guest, 'hive-http')
        lobby = service.lobbies['hive-http']
        assert all(member.is_player for member in lobby.members.values())

        host.post('/hivemind/start_game', headers=BROWSER)
        assert lobby.state.phase == HivePhase.WRITING and lobby.locked

        host.post('/hivemind/set_word?index=0', data={'text': 'Pizza'}, headers=BROWSER)
        guest.post('/hivemind/set_word?index=0', data={'text': 'pizza'}, headers=BROWSER)
        assert lobby.state.words(lobby.host.uid) == ['Pizza']

        host.post('/hivemind/set_ready', headers=BROWSER)
        assert lobby.state.phase == HivePhase.WRITING, 'one player still writing'
        guest.post('/hivemind/set_ready', headers=BROWSER)
        assert lobby.state.phase == HivePhase.REVEAL, 'everyone ready closes the round'
        assert all(lobby.state.score(member.uid) == 1 for member in lobby.members.values())

        # the host can decide that a near miss counts, and the scores follow
        host_uid = lobby.host.uid
        host.post(f'/hivemind/edit_word?uid={host_uid}&index=0', data={'text': 'sushi'},
                  headers=BROWSER)
        assert lobby.state.score(host_uid) == 0

        host.post('/hivemind/advance', headers=BROWSER)
        assert lobby.state.round_number == 2 and lobby.state.phase == HivePhase.WRITING

        host.post('/hivemind/restart_game', headers=BROWSER)
        assert lobby.state.phase == HivePhase.WAITING and not lobby.locked


def test_words_never_reach_another_players_page_before_the_reveal():
    with _client('172.20.0.3') as host, _client('172.20.0.4') as guest:
        _join(host, 'hive-http2'), _join(guest, 'hive-http2')
        host.post('/hivemind/start_game', headers=BROWSER)
        guest.post('/hivemind/set_word?index=0', data={'text': 'secret-word'}, headers=BROWSER)
        guest.post('/hivemind/set_ready', headers=BROWSER)

        page = host.get('/hivemind/hive-http2', headers=BROWSER).text
        assert 'secret-word' not in page
        assert '1 of 2 done' in page, 'the others only get the count'


def test_a_guest_cannot_drive_the_controls_or_rewrite_someone_elses_word():
    with _client('172.20.0.5') as host, _client('172.20.0.6') as guest:
        _join(host, 'hive-guest'), _join(guest, 'hive-guest')
        lobby = service.lobbies['hive-guest']
        host_uid = lobby.host.uid

        guest.post('/hivemind/start_game', headers=BROWSER)
        assert lobby.state.phase == HivePhase.WAITING
        guest.post('/hivemind/update_settings?total_rounds=19&seconds=5', headers=BROWSER)
        assert lobby.state.total_rounds == DEFAULT_ROUNDS
        assert lobby.state.seconds == DEFAULT_SECONDS
        guest.post('/hivemind/select_pack?id=whatever', headers=BROWSER)
        assert lobby.state.wordpack.name == 'Prompts'

        host.post('/hivemind/start_game', headers=BROWSER)
        host.post('/hivemind/set_word?index=0', data={'text': 'pizza'}, headers=BROWSER)
        host.post('/hivemind/set_ready', headers=BROWSER)
        guest.post('/hivemind/set_ready', headers=BROWSER)
        guest.post(f'/hivemind/edit_word?uid={host_uid}&index=0', data={'text': 'hijacked'},
                   headers=BROWSER)
        assert lobby.state.last().words(host_uid) == ['pizza']


def test_a_spectator_cannot_write_at_all():
    lobby, _, state = _playing('hive-spectator-write', {0: ['pizza']})
    watcher = lobby.create_member(um.create(name='watcher-hive-spectator-write'))
    for call in (hivemind_actions.set_word(lobby, watcher, 0, 'sneaky'),
                 hivemind_actions.set_ready(lobby, watcher)):
        try:
            asyncio.run(call)
            raise AssertionError('a spectator must not write')
        except ActionRejected: pass
    assert watcher.uid not in state.answers and watcher.uid not in state.ready


def test_the_host_can_set_the_clock_and_it_closes_the_round_by_itself():
    with _client('172.20.0.7') as host:
        _join(host, 'hive-clock')
        lobby = service.lobbies['hive-clock']
        host.post('/hivemind/play', headers=BROWSER)
        host.post('/hivemind/update_settings?total_rounds=2&seconds=1&same=1', headers=BROWSER)
        assert lobby.state.seconds == 1
        host.post('/hivemind/update_settings?seconds=50', headers=BROWSER)
        assert lobby.state.seconds == 1

    lobby, members = _game('hive-clock-run', players=2, seconds=1)

    async def play_out():
        await hivemind_actions.start(lobby, lobby.host)
        await asyncio.sleep(1.4)

    asyncio.run(play_out())
    assert lobby.state.phase == HivePhase.REVEAL, 'the clock closes the round on its own'


def test_history_filters_the_whole_team_and_only_records_the_displayed_deck():
    repo = DI.get(WordPackRepo)
    lobby, (a, b) = _game('hive-history', players=2, seconds=0)
    watcher = lobby.create_member(um.create())
    state = lobby.state
    prompts = state.wordpack = WordPack(words_=['Old', 'ALREADY  seen', 'New', 'NEW'])
    topics = state.topicpack = WordPack(words_=[f't{i}' for i in range(7)])
    repo.remember(prompts.id, a.uid, ['old'])
    repo.remember(prompts.id, b.uid, ['Already seen'])
    repo.remember(prompts.id, watcher.uid, ['New'])
    repo.remember(topics.id, b.uid, ['t6'])
    state.skip_seen = state.topics = True
    assert state.start([a.uid, b.uid]) and state.question == 'New'
    Game(a, lobby)
    assert repo.seen_words(prompts.id, a.uid) == ['New', 'old']
    assert repo.seen_words(prompts.id, b.uid) == ['Already seen']  # offline
    assert not repo.seen_words(topics.id, a.uid)
    assert state.reveal() and state.next_round()
    Game(a, lobby)
    Game(watcher, lobby)
    assert repo.seen_words(topics.id, a.uid) == topics.words[:6]
    assert not repo.seen_words(topics.id, watcher.uid)
    assert state.reveal()
    state.topicpack = WordPack(words_=['Other'])
    Game(b, lobby)
    assert repo.seen_words(topics.id, b.uid) == topics.words
    assert not repo.seen_words(state.topicpack.id, b.uid)
    assert not state.next_round() and state.phase == HivePhase.REVEAL and state.round_number == 2
    state.wordpack = WordPack(words_=['New'])
    assert state.next_round() and state.question == 'New'


def test_a_repeated_word_scores_once_except_on_different_topic_rows():
    from meme_games.apps.hivemind.domain import HiveRound

    same = HiveRound('q', {'a': ['pizza'] * 6, 'b': ['pizza']}, kind='same')
    assert same.points() == {'a': 1, 'b': 1}
    different = HiveRound('q', {'a': ['quartz'] * 6, 'b': ['other']}, kind='different')
    assert different.points()['a'] == 1
    topics = HiveRound('q', {'a': ['pizza', 'pasta'], 'b': ['pizza', 'pasta']}, kind='topics')
    assert topics.points()['a'] == 2


def test_hive_skip_seen_setting_is_host_only_and_never_recycles_short_topics():
    with _client('172.21.1.1') as host, _client('172.21.1.2') as guest:
        _join(host, 'hive-filter')
        _join(guest, 'hive-filter')
        lobby = service.lobbies['hive-filter']
        state = lobby.state
        state.topicpack = WordPack(words_=['1', '2', '3', '4', '5', '6'])
        DI.get(WordPackRepo).remember(state.topicpack.id, lobby.host.uid, ['1'])
        for client in (guest, host):
            client.post('/hivemind/update_settings', headers=BROWSER,
                        data=dict(topics='1', skip_seen='1', seconds='0'))
            assert state.skip_seen == (client is host)
        host.post('/hivemind/start_game', headers=BROWSER)
        assert not lobby.locked and state.phase == HivePhase.WAITING
        host.post('/hivemind/update_settings', headers=BROWSER, data=dict(topics='1', seconds='0'))
        host.post('/hivemind/start_game', headers=BROWSER)
        assert len(state.round_topics) == 6 and not state.skip_seen
