from collections import Counter

import fasthtml.common as fh

from meme_games.core import (Button, ButtonT, DI, Div, Form, H1, H2, Img, Input, Modal,
                             ModalCloseButton, ModalTitle, P, Span, TextArea, UkIcon)
from meme_games.domain import Lobby, is_host, is_player
from ..shared.general import GameShell
from ..shared.navigation import LobbyPage
from ..shared.settings import LobbyTools
from ..user import UserInfo
from ..word_packs.domain import WordPackRepo
from .actions import players
from .domain import (ANSWER_MAX, MAX_PLAYERS, MAX_ROUNDS, MIN_PLAYERS, WRONGCHAT,
                     PackError, Phase, WrongChatState, pack_pairs)


def Icon(name):
    return UkIcon(name, width=17, height=17, cls='shrink-0')


def Art():
    return Img(src='/static/images/wrongchat.svg', alt='', width=300, height=216, cls='wc-art')


def deck_size(pack):
    count = len(pack_pairs(pack))
    return f'{count} pair{"s" if count != 1 else ""}'


def DeckChoices(state):
    from .routes import select_pack
    selected = state.pack
    rows = []
    for pack in DI.get(WordPackRepo).get_all(limit=-1):
        current = selected and selected.id == pack.id
        if not current and '|' not in pack.words_: continue
        try:
            detail = deck_size(pack)
            action = Button('Selected' if current else 'Choose', disabled=bool(current),
                            hx_post=select_pack.to(id=pack.id), hx_swap='none',
                            cls=(ButtonT.default, 'uk-modal-close'))
        except PackError as error:
            detail, action = str(error), None
        rows.append(Div(Div(fh.Strong(pack.name), P(detail, cls='wc-meta'),
                            P(pack.get_author_name(), cls='wc-meta') if pack.author else None,
                            cls='min-w-0'), action, cls='wc-heading wc-deck-choice'))
    return Div(*rows, cls='max-h-[50vh] overflow-y-auto')


def DeckPicker():
    from ..word_packs.routes import index as word_packs
    from .routes import packs
    return Modal(ModalCloseButton(), ModalTitle('Question deck'),
                 P('Add one pair per line in Word Packs. Use two questions that invite similar replies.'),
                 P('First question? | Second question?', cls='font-mono text-sm my-3'),
                 Div(id='wc-decks'),
                 Div(fh.A('Manage Word Packs', Icon('external-link'), href=word_packs.to(),
                          target='_blank', rel='noopener', hx_boost='false', cls='wc-row underline'),
                     Button(Icon('refresh-cw'), 'Refresh', hx_get=packs, hx_target='#wc-decks',
                            cls=(ButtonT.default, 'gap-2')), cls='wc-heading flex-wrap mt-4'),
                 id='wc-deck-picker', hx_get=packs, hx_trigger='shown', hx_target='#wc-decks')


def DeckSetting(receiver, state):
    pack = state.pack
    name = pack.name if pack else 'Deck unavailable'
    if not is_host(receiver):
        return Span(Icon('book-open'), name, cls='wc-row wc-meta')
    try:
        detail = deck_size(pack)
    except PackError as error:
        detail = str(error)
    return Div(Button(Icon('book-open'), Span(name, cls='truncate'), Icon('chevron-down'),
                      cls=(ButtonT.default, 'gap-2 max-w-full'), data_ui='wrongchat-deck',
                      aria_label=f'Question deck, {name}', data_uk_toggle='target: #wc-deck-picker'),
               Span(detail, cls='wc-meta'), cls='wc-row min-w-0 max-w-full')


def Waiting(receiver, lobby, count):
    from .routes import play, start_game
    state = lobby.state
    can_join = not is_player(receiver) and count < MAX_PLAYERS and not lobby.locked
    needed = max(MIN_PLAYERS - count, 0)
    if needed:
        hint = f'Waiting for {needed} more player{"s" if needed != 1 else ""}'
    elif is_host(receiver):
        hint = 'Ready when you are'
    else:
        hint = 'Waiting for the host to start'
    controls = []
    if can_join:
        controls.append(Button(Icon('plus'), 'Join game', hx_post=play, hx_swap='none',
                               cls=(ButtonT.primary, 'gap-2'), data_ui='wrongchat-join'))
    if is_host(receiver) and (not can_join or not needed):
        controls.append(Form(
            fh.Label('Rounds', Input(type='number', name='rounds', value=str(state.total_rounds),
                                     min=1, max=MAX_ROUNDS, required=True, id='wc-rounds',
                                     hx_preserve='true', cls='w-20'), cls='wc-row text-sm'),
            Button('Start game', Icon('arrow-right'), disabled=bool(needed),
                   cls=(ButtonT.primary, 'gap-2'), data_ui='wrongchat-start'),
            hx_post=start_game, hx_swap='none', cls='wc-row'))
    return Div(
        Div(Div(Span(Icon('users'), f'{MIN_PLAYERS}–{MAX_PLAYERS} players', cls='wc-row wc-meta'),
                H1('Wrong Chat'),
                P('One player gets a different question. Read the replies, talk it out and spot the outsider.'),
                cls='wc-copy'),
            Art(), cls='wc-intro'),
        Div(DeckSetting(receiver, state), Span(hint, cls='wc-meta', role='status'), cls='wc-actions'),
        Div(*controls, cls='wc-actions') if controls else None,
        cls='wc-panel wc-waiting')


def Progress(state, **kwargs):
    writing = state.phase == Phase.WRITING
    count = len(state.answers if writing else state.votes)
    return Span(f'{count} / {len(state.scores)} {"replies" if writing else "votes"}',
                id='wrongchat-progress', cls='wc-meta', role='status', **kwargs)


def RoundHeader(receiver, state):
    from .routes import restart_game
    return Div(
        Div(Art(), H1('Wrong Chat'), cls='wc-row'),
        Div(Span(f'Round {state.round_number} of {state.total_rounds}', cls='wc-round'),
            Button('End game', hx_post=restart_game.to(round_id=state.round_id), hx_swap='none',
                   hx_confirm='End the match and clear all scores?', cls=(ButtonT.default, 'text-sm'))
            if is_host(receiver) and not state.finished else None, cls='wc-row'),
        cls='wc-heading wc-header')


def PrivateQuestion(receiver, state):
    question = state.question_for(receiver.uid) if is_player(receiver) else None
    if not question: return None
    return Div(Span(Icon('lock-keyhole'), 'Your question', cls='wc-row wc-kicker'),
               P(question, cls='wc-question', data_ui='wrongchat-question'), cls='wc-private')


def Writing(receiver, state):
    from .routes import answer
    if not is_player(receiver):
        contents = P('The players are writing. You’ll see their replies when everyone has sent one.')
    elif receiver.uid in state.answers:
        contents = Div(P(state.answers[receiver.uid], cls='wc-bubble'),
                       Span(Icon('check-check'), 'Sent. Waiting for the others…', cls='wc-row wc-meta'))
    else:
        contents = Form(
            fh.Input(type='hidden', name='round_id', value=state.round_id),
            TextArea(name='text', aria_label='Your reply', placeholder='Type your reply…',
                     required=True, maxlength=ANSWER_MAX, rows=3, autocomplete='off',
                     id=f'wc-draft-{state.round_id}', hx_preserve='true', cls='w-full'),
            Div(Span('Keep the question to yourself.', cls='wc-meta'),
                Button('Send reply', Icon('send'), cls=(ButtonT.primary, 'gap-2')), cls='wc-heading'),
            hx_post=answer, hx_swap='none')
    return Div(Div(H2('Private reply'), Progress(state), cls='wc-heading'),
               PrivateQuestion(receiver, state), contents, cls='wc-panel wc-stage')


def Replies(receiver, lobby, seated, voting=False):
    state = lobby.state
    revealed = state.phase == Phase.REVEAL
    counts = Counter(state.votes.values()) if revealed else {}
    rows = []
    for member in seated:
        uid = member.uid
        own = receiver.uid == uid
        option = voting and not own
        odd = revealed and uid == state.outsider
        if revealed:
            n = counts.get(uid, 0)
            end = Span(f'{n} vote{"s" if n != 1 else ""}', data_vote_count=str(n), cls='wc-meta')
        elif option:
            end = fh.Input(type='radio', name='target', value=uid, required=True, aria_label=member.name)
        elif state.votes.get(receiver.uid) == uid:
            end = Span(Icon('check'), 'Your vote', cls='wc-row wc-meta')
        else:
            end = Span('You', cls='wc-meta') if own else None
        row = fh.Label if option else Div
        rows.append(row(
            Div(Div(UserInfo(receiver, member.user, member.is_connected, member.is_host, avatar_cls='h-7 w-7'),
                    Span('Outsider', cls='wc-round') if odd else None, cls='wc-row'),
                P(state.answers[uid], cls='wc-reply'), cls='min-w-0'),
            end, cls='wc-option', data_outsider='true' if odd else None))
    return Div(*rows, cls='wc-list')


def Voting(receiver, lobby, seated):
    from .routes import vote
    state = lobby.state
    can_vote = is_player(receiver) and receiver.uid in state.scores and receiver.uid not in state.votes
    replies = Replies(receiver, lobby, seated, voting=can_vote)
    if can_vote:
        body = Form(
            fh.Input(type='hidden', name='round_id', value=state.round_id), replies,
            Button('Lock in vote', Icon('check'), cls=(ButtonT.primary, 'w-full gap-2')),
            id=f'wc-ballot-{state.round_id}', hx_preserve='true', hx_post=vote, hx_swap='none')
        hint = 'Discuss the replies, then pick the player who got a different question.'
    else:
        body = replies
        hint = 'Vote locked. Waiting for the others…' if is_player(receiver) else 'Watch the discussion while players vote.'
    return Div(Div(H2('Who’s in the wrong chat?'), Progress(state), cls='wc-heading'),
               PrivateQuestion(receiver, state), P(hint, cls='wc-meta'), body, cls='wc-panel wc-stage')


def Reveal(receiver, lobby, seated):
    from .routes import advance, restart_game
    state = lobby.state
    name = lobby.members[state.outsider].name
    outcome = f'{name} got caught!' if state.caught else f'{name} escaped!'
    winners = [lobby.members[uid].name for uid in state.winners()]
    result = None
    if winners:
        result = Div(Icon('trophy'), f'{winners[0]} wins!' if len(winners) == 1
                     else f'Joint winners — {", ".join(winners)}', cls='wc-row wc-result', data_ui='wrongchat-result')
    if is_host(receiver):
        action = restart_game if state.finished else advance
        control = Button('New game' if state.finished else 'Next round', Icon('arrow-right'),
                         hx_post=action.to(round_id=state.round_id), hx_swap='none',
                         cls=(ButtonT.primary, 'gap-2'))
    else:
        control = None
    return Div(result,
               Div(H2(outcome), control, cls='wc-heading'),
               Div(Div(Span('The group', cls='wc-kicker'), P(state.question)),
                   Div(Span('The outsider', cls='wc-kicker'), P(state.other_question)),
                   cls='wc-pair'),
               Replies(receiver, lobby, seated), cls='wc-panel wc-stage')


def Scoreboard(receiver, state, seated):
    waiting = state.phase == Phase.WAITING
    points = state.points()
    rows = []
    for member in sorted(seated, key=lambda m: -state.scores.get(m.uid, 0)):
        uid = member.uid
        score = None if waiting else Div(
            Span(f'+{points[uid]}', cls='wc-gain') if points.get(uid) else None,
            fh.Strong(str(state.scores[uid])), cls='wc-row')
        rows.append(Div(UserInfo(receiver, member.user, member.is_connected, member.is_host, avatar_cls='h-8 w-8'),
                        score, cls='wc-seat'))
    return Div(
        Div(H2('Players' if waiting else 'Scores', Span(str(len(seated)), cls='wc-count') if waiting else None),
            Button(Icon('link'), Span('Copy invite link'), cls=(ButtonT.default, 'gap-2 text-sm'),
                   onclick="""const url = location.href, label = this.querySelector('span:last-child');
                    if (!navigator.clipboard) window.prompt('Copy this link', url);
                    else navigator.clipboard.writeText(url).then(() => {
                      label.textContent = 'Copied!';
                      setTimeout(() => label.textContent = 'Copy invite link', 1800);
                    }).catch(() => window.prompt('Copy this link', url));""") if waiting else None,
            cls='wc-heading'),
        Div(*rows, cls='wc-seats') if rows else P('Join the game and send the link to your friends.', cls='wc-meta'),
        cls='wc-panel wc-score')


def Game(receiver, lobby: Lobby[WrongChatState], **kwargs):
    state = lobby.state
    seated = players(lobby)
    if state.phase == Phase.WAITING:
        stage = Waiting(receiver, lobby, len(seated))
    elif state.phase == Phase.WRITING:
        stage = Writing(receiver, state)
    elif state.phase == Phase.VOTING:
        stage = Voting(receiver, lobby, seated)
    else:
        stage = Reveal(receiver, lobby, seated)
    return Div(RoundHeader(receiver, state) if state.phase != Phase.WAITING else None,
               stage, Scoreboard(receiver, state, seated), id='game', cls='mg-game mg-game-wrongchat',
               data_ui='game', data_game=WRONGCHAT, data_phase=state.phase.value, **kwargs)


def MainBlock(receiver, lobby):
    from .routes import ws_url
    return (*LobbyPage(GameShell(Game(receiver, lobby), LobbyTools(receiver, lobby)),
                       hx_ext='ws', ws_connect=ws_url, user=receiver, no_image=True,
                       title=f'Wrong Chat lobby: {lobby.id}', page=WRONGCHAT),
            DeckPicker())
