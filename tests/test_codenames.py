import asyncio
from collections import Counter

from fasthtml.common import to_xml
from starlette.testclient import TestClient

from meme_games.apps.codenames import domain as codenames_domain
from meme_games.apps.codenames.actions import codenames_actions
from meme_games.apps.codenames.components.game import (BoardCard, CluePanel, EventLog, HostSettings,
                                                      PackSelectButton, PackSelectContents)
from meme_games.apps.word_packs.domain import WordPackRepo
from meme_games.apps.codenames.domain import (CardColor, CODENAMES, CodenamesState, GamePhase,
                                              LogEntry, TeamColor, WordCard)
from meme_games.core import DI
from meme_games.domain import LobbyService
from meme_games.domain.user import UserManager
from meme_games.main import app
from meme_games.apps.word_packs.domain import WordPack


service = DI.get(LobbyService)
users = DI.get(UserManager)


def ready_lobby(lobby_id='codenames-rules'):
    people = [users.create(name=f'agent-{lobby_id}-{index}') for index in range(4)]
    lobby = service.create_lobby(people[0], lobby_id, CODENAMES)
    members = [lobby.host, *[lobby.create_member(user) for user in people[1:]]]
    state: CodenamesState = lobby.state
    for member, team in zip(members, [TeamColor.RED, TeamColor.RED, TeamColor.BLUE, TeamColor.BLUE]):
        member.play()
        assert state.join(member, team)
    assert state.toggle_spymaster(members[0])
    assert state.toggle_spymaster(members[2])
    return lobby, members, state


def test_the_opening_turn_runs_twice_as_long():
    _, members, state = ready_lobby('codenames-opening-clock')
    state.clue_seconds, state.guess_seconds = 60, 45
    assert state.start()
    assert state.timer.total == 120

    spymaster = members[0] if state.turn == TeamColor.RED else members[2]
    assert state.give_clue(spymaster, 'signal', 1)
    assert state.timer.total == 90

    assert state.end_turn()
    assert state.timer.total == 60
    nxt = members[0] if state.turn == TeamColor.RED else members[2]
    assert state.give_clue(nxt, 'echo', 1)
    assert state.timer.total == 45


def test_start_builds_standard_board_and_role_requirements():
    _, members, state = ready_lobby('codenames-board')
    assert state.can_start()
    assert state.start()
    assert state.phase == GamePhase.CLUE
    assert len(state.board) == 25
    colors = Counter(card.color for card in state.board)
    assert colors[state.turn.card_color] == 9
    assert colors[state.turn.other.card_color] == 8
    assert colors[CardColor.NEUTRAL] == 7
    assert colors[CardColor.BOMB] == 1
    assert len({card.word.casefold() for card in state.board}) == 25
    assert not state.reveal(members[0], state.board[0].id), 'spymasters never guess'


def test_large_selected_wordpack_is_not_mixed_with_fallback_words():
    state = CodenamesState(wordpack=WordPack(name='Large', words_='\n'.join(f'custom-{n}' for n in range(30))))
    assert len(state._words()) == 30
    assert all(word.startswith('custom-') for word in state._words())


def test_clue_and_guess_advance_turn_without_leaking_roles():
    _, members, state = ready_lobby('codenames-turn')
    assert state.start()
    spymaster = members[0] if state.turn == TeamColor.RED else members[2]
    operative = members[1] if state.turn == TeamColor.RED else members[3]
    assert not state.give_clue(operative, 'signal', 2)
    assert not state.give_clue(spymaster, state.board[0].word, 2)
    assert not state.give_clue(spymaster, '   ', 2)
    assert state.give_clue(spymaster, 'signal', 2)
    assert state.guesses_left == 3

    own = next(card for card in state.board if card.color == state.turn.card_color)
    operative_html = to_xml(BoardCard(operative, state, own))
    spymaster_html = to_xml(BoardCard(spymaster, state, own))
    assert 'data-color="hidden"' in operative_html
    assert f'data-color="{own.color.value}"' not in operative_html
    assert f'data-color="{own.color.value}"' in spymaster_html

    old_turn = state.turn
    neutral = next(card for card in state.board if card.color == CardColor.NEUTRAL)
    assert state.reveal(operative, neutral.id)
    assert neutral.revealed
    assert state.phase == GamePhase.CLUE
    assert state.turn == old_turn.other


def test_bomb_immediately_awards_the_other_team():
    _, members, state = ready_lobby('codenames-bomb')
    assert state.start()
    spymaster = members[0] if state.turn == TeamColor.RED else members[2]
    operative = members[1] if state.turn == TeamColor.RED else members[3]
    assert state.give_clue(spymaster, 'danger', 1)
    old_turn = state.turn
    bomb = next(card for card in state.board if card.color == CardColor.BOMB)
    assert state.reveal(operative, bomb.id)
    assert state.phase == GamePhase.FINISHED
    assert state.winner == old_turn.other


def test_codenames_page_is_live_and_uses_shared_lobby_shell():
    with TestClient(app, client=('10.0.1.30', 1), raise_server_exceptions=False) as client:
        page = client.get('/codenames/codenames-page', headers={'user-agent': 'Mozilla/5.0 Firefox'})
    assert page.status_code == 200
    assert 'data-page="codenames"' in page.text
    assert 'data-ui="game-shell"' in page.text
    assert 'data-ui="settings-panel"' in page.text
    assert 'under construction' not in page.text.lower()


def test_join_team_route_moves_member_out_of_spectators():
    lobby_id = 'codenames-http-join'
    with TestClient(app, client=('10.0.1.31', 1), raise_server_exceptions=False) as client:
        client.get(f'/codenames/{lobby_id}', headers={'user-agent': 'Mozilla/5.0 Firefox'})
        response = client.post('/codenames/join_team?team=red')
    lobby = service.lobbies[lobby_id]
    assert response.status_code == 200
    assert lobby.host.is_player
    assert lobby.state.team_of(lobby.host) == TeamColor.RED


def _extra_operative(lobby, state, team, name):
    member = lobby.create_member(users.create(name=name))
    member.play()
    assert state.join(member, team)
    return member


def _clued_lobby(lobby_id, extra_operatives=0):
    lobby, members, state = ready_lobby(lobby_id)
    extras = {team: [_extra_operative(lobby, state, team, f'{lobby_id}-extra-{team.value}-{n}')
                     for n in range(extra_operatives)]
              for team in TeamColor}
    assert state.start()
    spymaster = members[0] if state.turn == TeamColor.RED else members[2]
    operatives = [members[1] if state.turn == TeamColor.RED else members[3], *extras[state.turn]]
    assert state.give_clue(spymaster, 'signal', 3)
    return lobby, state, spymaster, operatives


def test_a_single_pick_is_not_consensus_and_reveals_nothing():
    _, state, _, operatives = _clued_lobby('codenames-vote-partial', extra_operatives=1)
    card = state.board[0]
    assert state.vote(operatives[0], card.id)
    assert state.consensus() is None
    assert not card.revealed


def test_agreeing_operatives_commit_and_the_card_turns_over(monkeypatch):
    monkeypatch.setattr(codenames_domain, 'COMMIT_SECONDS', 0.05)
    lobby, state, _, operatives = _clued_lobby('codenames-vote-commit', extra_operatives=1)
    card = next(c for c in state.board if c.color == CardColor.NEUTRAL)

    async def play():
        for operative in operatives: await codenames_actions.vote(lobby, operative, card.id)
        await asyncio.sleep(0.4)

    asyncio.run(play())
    assert card.revealed
    assert not state.votes


def test_changing_a_pick_during_the_countdown_cancels_the_reveal(monkeypatch):
    monkeypatch.setattr(codenames_domain, 'COMMIT_SECONDS', 0.4)
    lobby, state, _, operatives = _clued_lobby('codenames-vote-reset', extra_operatives=1)
    first, second = state.board[0], state.board[1]

    async def play():
        for operative in operatives: await codenames_actions.vote(lobby, operative, first.id)
        await asyncio.sleep(0.05)
        await codenames_actions.vote(lobby, operatives[-1], second.id)
        await asyncio.sleep(0.6)

    asyncio.run(play())
    assert not first.revealed and not second.revealed
    assert state.consensus() is None


def test_timeout_opens_a_unanimous_pick_as_the_turn_closes():
    _, state, _, operatives = _clued_lobby('codenames-timeout-commit', extra_operatives=1)
    card = next(c for c in state.board if c.color == CardColor.NEUTRAL)
    turn = state.turn
    for operative in operatives: assert state.vote(operative, card.id)

    assert state.timeout()
    assert card.revealed
    assert state.phase == GamePhase.CLUE
    assert state.turn == turn.other
    assert [entry.kind for entry in state.log].index('timeout') < [entry.kind for entry in state.log].index('reveal')


def test_timeout_opens_an_own_card_and_still_ends_the_turn():
    _, state, _, operatives = _clued_lobby('codenames-timeout-own', extra_operatives=1)
    card = next(c for c in state.board if c.color == state.turn.card_color)
    turn = state.turn
    for operative in operatives: assert state.vote(operative, card.id)

    assert state.timeout()
    assert card.revealed
    assert state.phase == GamePhase.CLUE
    assert state.turn == turn.other
    assert state.guesses_left == 0


def test_timeout_on_a_unanimous_bomb_ends_the_game():
    _, state, _, operatives = _clued_lobby('codenames-timeout-bomb', extra_operatives=1)
    bomb = next(c for c in state.board if c.color == CardColor.BOMB)
    turn = state.turn
    for operative in operatives: assert state.vote(operative, bomb.id)

    assert state.timeout()
    assert bomb.revealed
    assert state.phase == GamePhase.FINISHED
    assert state.winner == turn.other
    kinds = [entry.kind for entry in state.log]
    assert 'turn' not in kinds[kinds.index('timeout'):]


def test_timeout_without_consensus_just_ends_the_turn():
    _, state, _, operatives = _clued_lobby('codenames-timeout-split', extra_operatives=1)
    card = state.board[0]
    assert state.vote(operatives[0], card.id)

    assert state.timeout()
    assert not card.revealed
    assert state.phase == GamePhase.CLUE


def test_an_expiring_round_opens_the_agreed_card_before_the_commit_countdown(monkeypatch):
    monkeypatch.setattr(codenames_domain, 'COMMIT_SECONDS', 0.8)
    lobby, members, state = ready_lobby('codenames-timeout-race')
    state.guess_seconds = 0.2
    extra = _extra_operative(lobby, state, TeamColor.RED, 'codenames-timeout-race-red')
    extra_blue = _extra_operative(lobby, state, TeamColor.BLUE, 'codenames-timeout-race-blue')

    async def play():
        await codenames_actions.start(lobby, members[0])
        red = state.turn == TeamColor.RED
        spymaster = members[0] if red else members[2]
        operatives = [members[1], extra] if red else [members[3], extra_blue]
        await codenames_actions.give_clue(lobby, spymaster, 'signal', 3)
        card = next(c for c in state.board if c.color == CardColor.NEUTRAL)
        for operative in operatives: await codenames_actions.vote(lobby, operative, card.id)
        await asyncio.sleep(1.1)
        return card

    card = asyncio.run(play())
    assert card.revealed
    assert state.phase == GamePhase.CLUE
    assert state.consensus() is None


def test_a_clue_may_contain_several_words():
    _, members, state = ready_lobby('codenames-multiword')
    assert state.start()
    spymaster = members[0] if state.turn == TeamColor.RED else members[2]
    assert state.give_clue(spymaster, 'jules verne', 2)
    assert state.clue == 'jules verne'


def test_a_finished_board_is_open_to_everyone():
    _, state, _, operatives = _clued_lobby('codenames-finished')
    bomb = next(card for card in state.board if card.color == CardColor.BOMB)
    hidden = next(card for card in state.board if not card.revealed and card is not bomb)
    assert state.reveal(operatives[0], bomb.id)
    assert state.phase == GamePhase.FINISHED
    assert not hidden.revealed
    assert f'data-color="{hidden.color.value}"' in to_xml(BoardCard(operatives[0], state, hidden))


def test_the_event_log_narrates_play_without_naming_hidden_colours():
    _, state, _, operatives = _clued_lobby('codenames-log')
    neutral = next(card for card in state.board if card.color == CardColor.NEUTRAL)
    turn = state.turn
    assert state.reveal(operatives[0], neutral.id)
    assert LogEntry('clue', team=turn.value, word='signal', number=3) in state.log
    assert LogEntry('reveal', team=turn.value, word=neutral.word, card='neutral') in state.log
    assert LogEntry('turn', team=turn.other.value) in state.log

    markup = to_xml(EventLog(state))
    # the log quotes every word it names, and 'code' is a board word that is also a
    # substring of 'codenames-log' - the quotes are what make this check mean anything
    hidden = {card.word for card in state.board if not card.revealed}
    assert not [word for word in hidden if f'"{word}"' in markup]
    assert f'"{neutral.word}"' in markup
    # the colours are what makes the log readable at a glance, so they are part of it
    assert f'data-team="{turn.value}"' in markup and 'mg-log-card' in markup


def test_wordpack_picker_is_outside_the_page_and_selects():
    headers = {'user-agent': 'Mozilla/5.0 Chrome/120', 'HX-Request': 'true'}
    with TestClient(app, client=('10.0.0.31', 1)) as host:
        page = host.get('/codenames/cn-pack', headers=headers)
        lobby = service.lobbies['cn-pack']
        controls = to_xml(HostSettings(lobby.host, lobby))
        extra = DI.get(WordPackRepo).upsert(WordPack(name='Codenames Extra', words_='alpha\nbeta\ngamma'))

        assert page.status_code == 200
        assert 'id="pack-select"' not in controls
        assert 'mg-pack-select-modal' in page.text and 'hx-trigger="shown"' in page.text
        # every member can open the browser; it is not buried in host-only controls
        assert 'data-uk-toggle="target: #pack-select"' in page.text
        assert 'data-uk-toggle="target: #pack-select"' not in controls
        assert lobby.state.wordpack.name in page.text

        picked = host.post('/codenames/select_pack', headers=headers, data={'id': extra.id})
        assert picked.status_code == 200
        assert lobby.state.wordpack.id == extra.id
        picker = host.get('/codenames/pack_select', headers=headers).text
        assert 'mg-pack-select-layout' in picker and 'id="editor"' in picker
        assert 'Codenames Extra' in picker and 'Select wordpack' in picker

        lobby.state.phase = GamePhase.CLUE
        button = to_xml(PackSelectButton(lobby.state))
        assert 'data-uk-toggle="target: #pack-select"' in button and 'disabled' not in button
        assert 'Game in progress' in to_xml(PackSelectContents(lobby.host, lobby.state))
        denied = host.post('/codenames/select_pack', headers=headers, data={'id': lobby.state.wordpack.id})
        assert 'Cannot select that wordpack' in denied.text


def test_guesses_stay_open_until_the_host_caps_them():
    lobby, members, state = ready_lobby('codenames-unlimited')
    assert state.unlimited_guesses
    controls = to_xml(HostSettings(lobby.host, lobby))
    assert 'name="unlimited_guesses"' in controls
    assert 'enctype="application/x-www-form-urlencoded"' in controls
    assert 'checked' in to_xml(HostSettings(lobby.host, lobby))
    assert state.start()
    spymaster = members[0] if state.turn == TeamColor.RED else members[2]
    operative = members[1] if state.turn == TeamColor.RED else members[3]
    assert state.give_clue(spymaster, 'signal', 1)
    assert 'guesses remaining' not in to_xml(CluePanel(operative, state))
    own = [card for card in state.board if card.color == state.turn.card_color]
    for card in own[:3]: assert state.reveal(operative, card.id)
    assert state.phase == GamePhase.GUESSING

    state.restart()
    state.unlimited_guesses = False
    assert state.start()
    spymaster = members[0] if state.turn == TeamColor.RED else members[2]
    operative = members[1] if state.turn == TeamColor.RED else members[3]
    assert state.give_clue(spymaster, 'signal', 1)
    assert '2 guesses remaining' in to_xml(CluePanel(operative, state))
    own = [card for card in state.board if card.color == state.turn.card_color and not card.revealed]
    assert state.reveal(operative, own[0].id)
    assert state.phase == GamePhase.GUESSING
    assert state.reveal(operative, own[1].id)
    assert state.phase == GamePhase.CLUE


def test_guests_see_codenames_settings_but_cannot_change_them():
    lobby, members, state = ready_lobby('codenames-settings-guest')
    state.clue_seconds, state.guess_seconds = 30, 20
    guest = to_xml(HostSettings(members[1], lobby))
    host = to_xml(HostSettings(lobby.host, lobby))

    assert 'value="30"' in guest and 'value="20"' in guest and 'checked' in guest
    assert 'hx-post' not in guest and 'Shuffle teams' not in guest
    assert 'hx-post' in host and 'Shuffle teams' in host


def test_host_can_toggle_unlimited_guesses():
    headers = {'user-agent': 'Mozilla/5.0 Chrome/120', 'HX-Request': 'true'}
    with TestClient(app, client=('10.0.0.41', 1)) as host:
        host.get('/codenames/cn-unlimited', headers=headers)
        lobby = service.lobbies['cn-unlimited']
        off = host.post('/codenames/update_settings', headers=headers,
                        data={'clue_seconds': '30', 'guess_seconds': '20'})
        assert off.status_code == 200
        assert lobby.state.unlimited_guesses is False
        assert lobby.state.clue_seconds == 30
        on = host.post('/codenames/update_settings', headers=headers,
                       data={'clue_seconds': '30', 'guess_seconds': '20', 'unlimited_guesses': '1'})
        assert on.status_code == 200
        assert lobby.state.unlimited_guesses is True


def test_shuffle_teams_keeps_sizes_and_clears_spymasters():
    _, members, state = ready_lobby('codenames-shuffle')
    before = {team: len(state.team_uids(team)) for team in TeamColor}
    assert state.shuffle_teams()
    assert {team: len(state.team_uids(team)) for team in TeamColor} == before
    assert not state.spymasters
    assert set(state.players) == {member.uid for member in members}
    state.phase = GamePhase.CLUE
    assert not state.shuffle_teams()


def test_codenames_deals_only_unseen_pack_cards_and_records_visible_boards():
    from meme_games.apps.codenames.components.game import Board
    from meme_games.apps.codenames.agent import CodenamesAgentGame
    repo = DI.get(WordPackRepo)
    lobby, members, state = ready_lobby('cn-history')
    watcher = lobby.create_member(users.create())
    pack = state.wordpack = WordPack(words_=[f'Card {i}' for i in range(27)])
    repo.remember(pack.id, members[0].uid, ['Card 0'])
    repo.remember(pack.id, members[2].uid, ['CARD 1'])
    repo.remember(pack.id, watcher.uid, ['Card 2'])
    state.skip_seen = True
    assert state.start()
    assert {card.word for card in state.board} == set(pack.words[2:])
    Board(members[1], state)
    Board(watcher, state)
    CodenamesAgentGame().snapshot(lobby, members[3])
    for member in [members[1], members[3]]:
        assert set(repo.seen_words(pack.id, member.uid)) == set(pack.words[2:])
    assert repo.seen_words(pack.id, watcher.uid) == ['Card 2']
    state.restart()
    assert not state.start() and not state.board
    state.skip_seen = False
    assert state.start()
