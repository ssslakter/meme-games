"""The spotlight, private ballots and a lobby's question history."""
from fasthtml.common import to_xml

from meme_games.apps.literallyme.components import Ballot, Game, LiterallyMeSettings
from meme_games.apps.literallyme.domain import (
    ANSWER_MAX, LITERALLYME, MAX_ROUNDS_PER_PLAYER, LiterallyMePhase as Phase, LiterallyMeState)
from meme_games.apps.word_packs.domain import WordPack, WordPackRepo
from meme_games.core import DI
from meme_games.domain import Lobby, LobbyService, User, UserManager

PLAYERS = ['a', 'b', 'c', 'd']


def _write(state):
    for uid in state.players: assert state.answer(uid, f'reply-{uid}')
    assert state.phase == Phase.VOTING


def _guess(state, voter, author):
    return state.vote(voter, state.choices.index(author) + 1)


def _all_correct(state):
    _write(state)
    for uid in state.players:
        if uid != state.focus_uid: assert _guess(state, uid, state.focus_uid)
    assert state.phase == Phase.REVEAL


def test_a_vote_pays_exactly_once_and_only_after_everyone_guesses():
    state = LiterallyMeState()
    assert not state.start(PLAYERS[:2]) and not state.start(['a', 'a', 'b'])
    assert not state.set_rounds_per_player(0)
    assert not state.set_rounds_per_player(MAX_ROUNDS_PER_PLAYER + 1)
    assert state.start(PLAYERS)
    focus, mimic, second, third = state.players
    assert not state.start(PLAYERS) and not state.set_rounds_per_player(2)
    assert not state.vote(mimic, 1)
    assert not state.answer(focus, '   ') and not state.answer(focus, 'x' * (ANSWER_MAX + 1))
    assert not state.answer('watcher', 'nope')
    assert state.answer(focus, ' 5   min ') and not state.answer(focus, 'rewrite')
    assert not state.answer(mimic, '5 MIN')
    for uid in (mimic, second, third): assert state.answer(uid, uid)
    assert state.phase == Phase.VOTING and set(state.choices) == set(PLAYERS)
    assert not state.answer(mimic, 'late') and not state.next_round()
    assert not state.vote(mimic, 0) and not state.vote(mimic, 5)
    assert not _guess(state, focus, second) and not _guess(state, 'watcher', focus)
    assert not _guess(state, mimic, mimic)
    assert _guess(state, mimic, focus) and not _guess(state, mimic, second)
    assert _guess(state, second, mimic)
    assert not state.round_points() and not state.totals()
    assert _guess(state, third, mimic)
    assert not _guess(state, third, mimic)
    assert state.round_points() == state.totals() == {mimic: 3}
    assert state.next_round()
    assert state.score(mimic) == 3 and not state.answers and not state.votes and not state.choices


def test_each_player_gets_a_turn_before_anyone_repeats_and_ties_are_shared():
    lobby = Lobby()
    state = lobby.play_game(LITERALLYME)
    for uid in PLAYERS: lobby.create_member(User(uid, uid.upper())).play()
    assert state.set_rounds_per_player(2)
    assert state.start(PLAYERS)
    order = []
    for i in range(8):
        if i: assert state.next_round()
        order.append(state.focus_uid)
        assert not state.finished
        _all_correct(state)
    assert set(order[:4]) == set(order[4:]) == set(PLAYERS)
    assert state.finished and not state.next_round()
    assert all(state.score(uid) == 6 for uid in PLAYERS)
    assert to_xml(Game(lobby.host, lobby)).count('data-winner="true"') == 4


def test_lobby_remembers_each_deck_through_rematches_and_recycles_only_when_exhausted():
    pack = WordPack(words_=' First {name}? \nsecond\n FIRST   {name}?\n\nthird')
    other = WordPack(words_='A single question')
    state = LiterallyMeState(wordpack=pack)
    assert not state.select_pack(WordPack(words_='   '))
    assert not LiterallyMeState(wordpack=None).start(PLAYERS)
    assert state.start(PLAYERS)
    first = state.question
    assert not state.select_pack(other)
    _all_correct(state)
    assert state.select_pack(other) and state.deck_progress() == (0, 1)
    assert state.next_round() and state.question == 'A single question'
    state.restart()
    assert state.start(PLAYERS) and state.question == 'A single question'
    state.restart()
    assert state.select_pack(pack) and state.deck_progress() == (1, 3)
    assert LiterallyMeState(wordpack=pack).deck_progress() == (0, 3)
    assert state.start(PLAYERS)
    second = state.question
    _all_correct(state)
    assert state.next_round() and state.deck_progress() == (3, 3)
    last = state.question
    assert {first, second, last} == {'First {name}?', 'second', 'third'}
    _all_correct(state)
    assert state.next_round() and state.question != last and state.deck_progress() == (1, 3)


def test_exhausted_deck_preserves_the_reveal_and_tracks_its_original_pack():
    lobby = Lobby()
    state = lobby.play_game(LITERALLYME)
    for uid in PLAYERS: lobby.create_member(User(uid, uid.upper())).play()
    repo = DI.get(WordPackRepo)
    original = WordPack(words_='Where did {name} go?')
    replacement = WordPack(words_='What would {name} wear?')
    state.skip_seen = True
    assert state.select_pack(original) and state.start(PLAYERS)
    Game(lobby.host, lobby)
    repo.forget(original.id, lobby.host.uid)
    _all_correct(state)
    assert not state.next_round()
    assert state.phase == Phase.REVEAL and state.round_number == 1
    assert state.select_pack(replacement)
    Game(lobby.host, lobby)
    assert not repo.seen_words(original.id, lobby.host.uid)
    guest = next(m for m in lobby.members.values() if not m.is_host)
    Game(guest, lobby)
    assert repo.seen_words(original.id, guest.uid) == original.words
    assert not repo.seen_words(replacement.id, guest.uid)
    assert state.next_round() and state.question == replacement.words[0]


def test_questions_and_choices_are_rendered_for_the_receiver():
    lobby = Lobby()
    state = lobby.play_game(LITERALLYME)
    for uid in PLAYERS: lobby.create_member(User(uid, f'Name-{uid}')).play()
    spectator = lobby.create_member(User('watch', 'Watching'))
    assert state.select_pack(WordPack(words_='What would {name} say about {something}?'))
    assert state.start(PLAYERS)
    focus, mimic, second, third = state.players
    assert state.answer(focus, 'top secret')
    assert 'top secret' in to_xml(Game(lobby.members[focus], lobby))
    for receiver in (lobby.members[mimic], spectator):
        markup = to_xml(Game(receiver, lobby))
        assert f'What would Name-{focus} say about {{something}}?' in markup
        assert 'top secret' not in markup
    assert 'hx-post' not in to_xml(LiterallyMeSettings(spectator, lobby))
    for uid in (mimic, second, third): assert state.answer(uid, f'answer-{uid}')
    assert _guess(state, mimic, focus)
    anon = to_xml(Ballot(spectator, lobby))
    assert 'top secret' in anon and 'Name-' not in anon and 'hx-post' not in anon
    assert 'Your guess' not in anon and 'Real answer' not in anon
    assert 'Your guess' in to_xml(Ballot(lobby.members[mimic], lobby))
    assert 'hx-post' not in to_xml(Ballot(lobby.members[focus], lobby))
    ballot = to_xml(Ballot(lobby.members[second], lobby))
    assert ballot.count('hx-post="/literallyme/vote?') == len(PLAYERS) - 1
    assert 'Your answer' in ballot and 'Your guess' not in ballot and 'data-uid' not in ballot
    assert _guess(state, second, mimic) and _guess(state, third, focus)
    reveal = to_xml(Game(spectator, lobby))
    assert 'Real answer' in reveal and f'Fooled Name-{second}' in reveal
    assert 'Next round' not in reveal


def test_persistent_lobby_restores_the_ballot_and_seen_questions():
    service, users = DI.get(LobbyService), DI.get(UserManager)
    lobby = service.create_lobby(users.create(name='Greg'), 'lm-save', LITERALLYME, persistent=True)
    try:
        for name in ('Sam', 'Jordan'): lobby.create_member(users.create(name=name))
        for member in lobby.members.values(): member.play()
        pack = DI.get(WordPackRepo).find('Literally Me')
        state = lobby.state
        assert state.select_pack(pack) and state.start(list(lobby.members))
        lobby.lock()
        _write(state)
        focus, first, second = state.players
        assert _guess(state, first, focus)
        service.update(lobby)
        service.evict_lobby(lobby.id)
        restored = service.get_lobby(lobby.id).state
        assert restored == state and restored is not state
        assert _guess(restored, second, first) and restored.score(first) == 2
        restored.restart()
        assert restored.start(PLAYERS) and restored.question != state.question
        restored.remove_player(PLAYERS[0])
        assert restored.phase == Phase.WAITING and restored.deck_progress() == (2, len(pack.words))
    finally:
        service.delete_lobby(lobby.id)


def test_default_deck_has_named_questions_and_the_wedding_prompt():
    state = LiterallyMeState.from_dict({})
    assert state.wordpack.name == 'Literally Me'
    assert all('{name}' in question for question in state.wordpack.words)
    assert any('late to their own wedding' in question for question in state.wordpack.words)
