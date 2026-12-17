from collections import Counter
from typing import Any

import fasthtml.common as fh

from meme_games.core import (FT, Button, ButtonT, DI, Div, Form, H1, H2, Input, Modal,
                             ModalTitle, P, Span, TextArea, UkIcon)
from meme_games.domain import Lobby, LobbyMember, User, is_host, is_player
from ..shared.general import DialogClose, GameArt, GameShell, PlayerRail, RosterCard, WaitingCard
from ..shared.navigation import LobbyPage
from ..shared.settings import LobbyTools
from ..user import UserInfo
from ..word_packs.components import CustomTags, PickerSearch, SkipSeen
from ..word_packs.domain import WordPackRepo
from .actions import player_ids, players
from .domain import (ANSWER_MAX, MAX_PLAYERS, MIN_PLAYERS, WRONGCHAT,
                     PackError, Phase, WrongChatState)


def Icon(name):
    return UkIcon(name, width=17, height=17, cls='shrink-0')


def deck_size(count):
    return f'{count} pair{"s" if count != 1 else ""}'


def DeckChoices(lobby):
    from .routes import select_pack
    state = lobby.state
    uids = player_ids(lobby)
    selected = state.pack
    rows = []
    for pack in DI.get(WordPackRepo).get_all(game=WRONGCHAT):
        current = selected and selected.id == pack.id
        if not current and '|' not in pack.words_: continue
        try:
            detail = deck_size(len(state.available_pairs(pack, uids)))
            action = Button('Selected' if current else 'Choose', disabled=bool(current),
                            hx_post=select_pack.to(id=pack.id), hx_swap='none',
                            cls=(ButtonT.default, 'uk-modal-close'))
        except PackError as error:
            detail, action = str(error), None
        rows.append(Div(Div(fh.Strong(pack.name), CustomTags(pack),
                            P(f'{detail} · {pack.get_author_name()}' if pack.author else detail, cls='wc-meta'),
                            cls='min-w-0'), action, cls='wc-heading wc-deck-choice'))
    return Div(PickerSearch(*rows), cls='max-h-[50vh] overflow-y-auto')


def DeckPicker():
    from ..word_packs.routes import index as word_packs
    from .routes import packs
    return Modal(Div(ModalTitle('Question deck'), DialogClose(), cls='pr-10'),
                 P('Add one pair per line in Word Packs. Use two questions that invite similar replies.'),
                 P('First question? | Second question?', cls='font-mono text-sm my-3'),
                 Div(id='wc-decks'),
                 Div(fh.A('Manage Word Packs', Icon('external-link'), href=word_packs.to(),
                          target='_blank', rel='noopener', hx_boost='false', cls='wc-row underline'),
                     Button(Icon('refresh-cw'), 'Refresh', hx_get=packs, hx_target='#wc-decks',
                            cls=(ButtonT.default, 'gap-2')), cls='wc-heading flex-wrap mt-4'),
                 id='wc-deck-picker', hx_get=packs, hx_trigger='shown', hx_target='#wc-decks')


def DeckSetting(name: str, detail: str | None) -> FT:
    if detail is None:
        return Span(Icon('book-open'), name, cls='wc-row wc-meta')
    return Div(Button(Icon('book-open'), Span(name, cls='truncate'), Icon('chevron-down'),
                      cls=(ButtonT.default, 'gap-2 max-w-full'), data_ui='wrongchat-deck',
                      aria_label=f'Question deck, {name}', data_uk_toggle='target: #wc-deck-picker'),
               Span(detail, cls='wc-meta'), cls='wc-row min-w-0 max-w-full')


def MatchSettings(receiver: LobbyMember | User, lobby: Lobby[WrongChatState], **kwargs: Any) -> FT:
    from .routes import rounds, skip_seen
    state = lobby.state
    editable = is_host(receiver) and state.phase == Phase.WAITING
    pack = state.pack
    limit = detail = None
    if editable or (state.skip_seen and state.phase == Phase.WAITING):
        try:
            limit = len(state.available_pairs(pack, player_ids(lobby)))
            detail = deck_size(limit) if limit else 'No unseen pairs left. Change decks or allow repeats.'
        except PackError as error:
            detail = str(error)
    count = min(state.total_rounds, limit) if limit else state.total_rounds
    return Div(
        DeckSetting(pack.name if pack else 'Deck unavailable', detail if editable else None),
        SkipSeen(state.skip_seen, editable, hx_post=skip_seen if editable else None,
                 hx_trigger='change', hx_swap='none'),
        fh.Label('Rounds', Input(type='number', name='rounds', value=str(count),
                                 min=1, max=limit, required=True, id='wc-rounds',
                                 disabled=not editable, cls='w-20',
                                 hx_post=rounds if editable else None,
                                 hx_trigger='change', hx_swap='none'), cls='wc-row text-sm'),
        id='wc-settings', cls='space-y-3', **kwargs)


def Waiting(receiver: LobbyMember | User, count: int) -> FT:
    from .routes import start_game
    needed = max(MIN_PLAYERS - count, 0)
    status = f'Waiting for {needed} more player{"s" if needed != 1 else ""}' if needed else f'Players · {count}'
    return WaitingCard(WRONGCHAT, 'Wrong Chat', status, start_game if is_host(receiver) else None,
                       ready=not needed, include='#wc-rounds')


def Progress(state, **kwargs):
    writing = state.phase == Phase.WRITING
    count = len(state.answers if writing else state.votes)
    return Span(f'{count} / {len(state.scores)} {"replies" if writing else "votes"}',
                id='wrongchat-progress', cls='wc-meta', role='status', **kwargs)


def RoundHeader(receiver, state):
    from .routes import restart_game
    return Div(
        Div(GameArt(WRONGCHAT, 'wc-art'), H1('Wrong Chat'), cls='wc-row'),
        Div(Span(f'Round {state.round_number} of {state.total_rounds}', cls='wc-round'),
            Button('End game', hx_post=restart_game.to(round_id=state.round_id), hx_swap='none',
                   hx_confirm='End the match and clear all scores?', cls=(ButtonT.default, 'text-sm'))
            if is_host(receiver) and not state.finished else None, cls='wc-row'),
        cls='wc-heading wc-header')


def PrivateQuestion(receiver, state):
    question = state.question_for(receiver.uid) if is_player(receiver) else None
    if not question: return None
    state.views.record(receiver, [question])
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
               PrivateQuestion(receiver, state), contents, cls='mg-panel wc-stage')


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
               PrivateQuestion(receiver, state), P(hint, cls='wc-meta'), body, cls='mg-panel wc-stage')


def Reveal(receiver, lobby, seated):
    from .routes import advance, restart_game
    state = lobby.state
    state.views.record(receiver, [state.question, state.other_question])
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
               Replies(receiver, lobby, seated), cls='mg-panel wc-stage')


def Scoreboard(receiver: LobbyMember | User, lobby: Lobby[WrongChatState], seated: list[LobbyMember]) -> FT:
    from .routes import play
    state = lobby.state
    waiting = state.phase == Phase.WAITING
    points = state.points()
    rows = []
    for member in sorted(seated, key=lambda m: -state.scores.get(m.uid, 0)):
        uid = member.uid
        score = None if waiting else Div(
            Span(f'+{points[uid]}', cls='wc-gain') if points.get(uid) else None,
            fh.Strong(str(state.scores[uid])), cls='wc-row')
        rows.append(Div(UserInfo(receiver, member.user, member.is_connected, member.is_host, avatar_cls='h-12 w-12'),
                        score, cls='flex items-center justify-between gap-2'))
    can_join = waiting and not is_player(receiver) and len(seated) < MAX_PLAYERS and not lobby.locked
    join = Button('Join', hx_post=play, hx_swap='none', cls=(ButtonT.default, 'w-full'),
                  data_ui='wrongchat-join') if can_join else None
    return RosterCard('Players' if waiting else 'Scores', rows, join,
                      data_ui='wrongchat-scoreboard')


def Game(receiver: LobbyMember | User, lobby: Lobby[WrongChatState], **kwargs: Any) -> FT:
    state = lobby.state
    seated = players(lobby)
    if state.phase == Phase.WAITING:
        stage = Waiting(receiver, len(seated))
    elif state.phase == Phase.WRITING:
        stage = Writing(receiver, state)
    elif state.phase == Phase.VOTING:
        stage = Voting(receiver, lobby, seated)
    else:
        stage = Reveal(receiver, lobby, seated)
    return Div(PlayerRail(receiver, lobby, Scoreboard(receiver, lobby, seated)),
               Div(RoundHeader(receiver, state) if state.phase != Phase.WAITING else None,
                   stage, cls='min-w-0 space-y-4'),
               id='game', cls='mg-game mg-player-layout mg-game-wrongchat grid min-w-0 items-start gap-6',
               data_ui='game', data_game=WRONGCHAT, data_phase=state.phase.value, **kwargs)


def MainBlock(receiver: LobbyMember | User, lobby: Lobby[WrongChatState]) -> tuple:
    from .routes import ws_url
    return (*LobbyPage(GameShell(Game(receiver, lobby), LobbyTools(receiver, lobby, MatchSettings(receiver, lobby), show_chat=False)),
                       hx_ext='ws', ws_connect=ws_url, user=receiver, no_image=True,
                       title=f'Wrong Chat lobby: {lobby.id}', page=WRONGCHAT),
            DeckPicker())
