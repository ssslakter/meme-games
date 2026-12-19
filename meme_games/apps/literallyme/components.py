from meme_games.core import *
from meme_games.domain import Lobby as _Lobby, LobbyMember, User, is_host, is_player
from ..shared import *
from ..shared.scoreboard import Result, ScoreGame, players
from ..user import Avatar, UserInfo
from ..word_packs.components import PackPickerModal, PacksSelect, SkipSeen, WordPackEditor, wordpack_manager
from .domain import (ANSWER_MAX, LITERALLYME, MAX_ROUNDS_PER_PLAYER, MIN_PLAYERS,
                     LiterallyMePhase as Phase, LiterallyMeState)

Lobby = _Lobby[LiterallyMeState]


def Waiting(receiver, lobby: Lobby):
    from .routes import start_game
    seated = [member.uid for member in players(lobby)]
    state = lobby.state
    status = (f'Waiting for at least {MIN_PLAYERS} players' if len(seated) < MIN_PLAYERS
              else f'Players · {len(seated)}')
    if is_host(receiver) and state.skip_seen:
        count = len(state.available(seated))
        status += f' · Unseen questions · {count}' if count else ' · Change decks or allow repeats'
    return WaitingCard(LITERALLYME, 'Literally Me', status, start_game if is_host(receiver) else None,
                       ready=state.can_start(seated), data_ui='literallyme-waiting')


def Question(lobby: Lobby):
    state = lobby.state
    focus = lobby.members[state.focus_uid]
    return Div(
        Div(Span(f'Round {state.round_number} / {state.total_rounds}',
                 cls='shrink-0 text-xs uppercase tracking-wide opacity-60'),
            Div(Avatar(focus.user, cls='h-8 w-8 shrink-0'), Span(focus.name, cls='truncate font-semibold'),
                cls='flex min-w-0 items-center gap-2'),
            cls='flex items-center justify-between gap-3'),
        H2(state.question.replace('{name}', focus.name), cls='m-0 text-balance text-center'),
        cls='space-y-4', data_ui='literallyme-question')


def Status(state: LiterallyMeState, **kwargs):
    if state.phase == Phase.WRITING:
        text = f'{len(state.answers)} of {len(state.players)} answered'
    elif state.phase == Phase.VOTING:
        text = f'{len(state.votes)} of {len(state.players) - 1} guessed'
    else:
        return None
    return Span(text, id='literallyme-status', cls='text-center text-sm opacity-60',
                aria_live='polite', data_ui='literallyme-status', **kwargs)


def AnswerArea(receiver, lobby: Lobby, **kwargs):
    from .routes import answer
    state = lobby.state
    if not is_player(receiver):
        return P('The players are writing their answers.', cls=(TextT.muted, 'm-0 text-center'))
    if receiver.uid in state.answers:
        content = Div(P(state.answers[receiver.uid], cls='m-0 font-medium'),
                      P('Answer submitted', cls=(TextT.muted, 'm-0 text-sm')),
                      cls='space-y-2 rounded-lg border bg-card p-4 text-center')
    else:
        name = lobby.members[state.focus_uid].name
        instruction = ('It’s your turn in the spotlight. Answer as yourself.'
                       if receiver.uid == state.focus_uid else f'Write an answer that sounds like {name}.')
        content = Form(
            FormLabel(instruction, fr='literallyme-text', cls='block text-center'),
            TextArea(name='text', id='literallyme-text', placeholder='Your answer', required=True,
                     rows=3, maxlength=ANSWER_MAX, autocomplete='off', cls='w-full resize-y'),
            Button('Submit answer', type='submit', cls=(ButtonT.primary, 'w-full')),
            hx_post=answer.to(round_id=state.round_id), hx_swap='none', cls='space-y-3')
    return Div(content, id='literallyme-answer', data_ui='literallyme-answer', **kwargs)


def Ballot(receiver, lobby: Lobby, **kwargs):
    """Only the voter's own answer and pick are labelled. Post positions, never author ids."""
    from .routes import vote
    state = lobby.state
    uid = receiver.uid
    focus = lobby.members[state.focus_uid]
    if not is_player(receiver) or uid == state.focus_uid:
        hint = 'The others are guessing which answer is yours.' if uid == focus.uid else 'The players are guessing.'
    elif uid in state.votes:
        hint = 'You’ve made your guess.'
    else:
        hint = f'Which answer did {focus.name} write?'

    def option(number, author):
        own, picked = author == uid, author == state.votes.get(uid)
        content = (Span(str(number), cls='shrink-0 text-xs tabular-nums opacity-60'),
                   Span(state.answers[author], cls='min-w-0 flex-1 text-base'))
        layout = 'flex w-full items-center gap-3 rounded-lg border px-4 py-3 text-left'
        if state.can_vote(uid) and not own:
            return Button(*content, UkIcon('chevron-right', cls='shrink-0', width=18, height=18),
                          cls=(ButtonT.default, layout, 'h-auto whitespace-normal'),
                          hx_post=vote.to(round_id=state.round_id, choice=number), hx_swap='none',
                          data_ui='literallyme-choice')
        label = 'Your answer' if own else 'Your guess' if picked else ''
        return Div(*content, Span(label, cls='text-xs font-semibold') if label else None,
                   cls=classes(layout, 'border-primary bg-primary/10' if picked else 'bg-muted/40'),
                   data_ui='literallyme-choice')

    return Div(P(hint, cls='m-0 text-center font-medium'),
               *[option(i, uid) for i, uid in enumerate(state.choices, 1)],
               id='literallyme-ballot', cls='space-y-3', data_ui='literallyme-ballot', **kwargs)


def Reveal(receiver, lobby: Lobby):
    state = lobby.state
    points = state.round_points()
    rows = []
    for uid in state.choices:
        member = lobby.members[uid]
        real = uid == state.focus_uid
        names = [lobby.members[voter].name for voter, author in state.votes.items() if author == uid]
        details = []
        if state.votes.get(uid) == state.focus_uid: details.append('Guessed correctly')
        if names: details.append(('Guessed by ' if real else 'Fooled ') + ', '.join(names))
        rows.append(Div(
            Div(UserInfo(receiver, member.user, member.is_connected, member.is_host, avatar_cls='h-8 w-8'),
                Span('Real answer', cls='shrink-0 text-sm font-semibold') if real
                else ColoredPoints(points.get(uid, 0)),
                cls='flex items-center justify-between gap-2'),
            P(state.answers[uid], cls='m-0 font-medium'),
            P(' · '.join(details) or 'No guesses', cls=(TextT.muted, 'm-0 text-sm')),
            cls=classes('space-y-2 rounded-lg border p-4', 'border-primary bg-primary/10' if real else 'bg-card'),
            data_ui='literallyme-reply', data_real='true' if real else None))
    return Div(*rows, cls='space-y-3', data_ui='literallyme-reveal')


def RoundControl(receiver, lobby: Lobby):
    from .routes import advance, restart_game
    if not is_host(receiver): return None
    if lobby.state.finished:
        return Button('New game', hx_post=restart_game, hx_swap='none',
                      cls=(ButtonT.primary, 'w-full'), data_ui='literallyme-new')
    return Button('Next round', hx_post=advance.to(round_id=lobby.state.round_id), hx_swap='none',
                  cls=(ButtonT.primary, 'w-full'), data_ui='literallyme-next')


def Game(receiver: LobbyMember | User, lobby: Lobby, **kwargs):
    from .routes import play
    state = lobby.state
    if state.phase == Phase.WAITING:
        return ScoreGame(receiver, lobby, Waiting(receiver, lobby), play=play, **kwargs)
    if receiver.uid in state.players:
        state.views.record(receiver, [state.question])
    if state.phase == Phase.REVEAL:
        return ScoreGame(receiver, lobby, Result(lobby), Question(lobby), Reveal(receiver, lobby),
                         RoundControl(receiver, lobby), play=play, **kwargs)
    content = AnswerArea(receiver, lobby) if state.phase == Phase.WRITING else Ballot(receiver, lobby)
    return ScoreGame(receiver, lobby, Question(lobby), content, Status(state),
                     play=play, **kwargs)


def SelectEditor(member, pack, state: LiterallyMeState):
    from .routes import select_pack
    label = ('Round in progress' if not state.can_change_pack() else
             'Must be host to select' if not is_host(member) else
             'Empty deck' if not pack or not pack.words else None)
    return WordPackEditor(pack, readonly=True, cls='mg-pack-select-editor [&_textarea]:whitespace-pre-wrap',
                          form_kwargs=dict(hx_post=select_pack, hx_swap='none'),
                          submit_button=Button(label or 'Select this deck', disabled=bool(label)),
                          hx_on__after_request="UIkit.modal('#pack-select').hide()")


def PackSelectContents(member, state: LiterallyMeState):
    from .routes import editor_readonly
    return Div(Div(PacksSelect(wordpack_manager.get_all(game=LITERALLYME, metadata_only=True), editor_readonly,
                               hx_target='#pack-select #editor', hx_swap='outerHTML'),
                   cls='mg-pack-select-list overflow-auto'),
               SelectEditor(member, state.wordpack, state), cls='mg-pack-select-layout')


def PackSelectModal():
    from .routes import pack_select
    return PackPickerModal(pack_select, 'Question deck')


def LiterallyMeSettings(receiver, lobby: Lobby, **kwargs):
    from .routes import restart_game, update_settings
    state = lobby.state
    waiting = state.phase == Phase.WAITING
    host = is_host(receiver)
    editable = host and state.can_change_pack()
    seen, total = state.deck_progress()
    post = dict(hx_post=update_settings, hx_swap='none') if editable else {}
    return Div(
        Button('New game', hx_post=restart_game, hx_swap='none',
               hx_confirm='Clear the scores and move offline players to spectators?',
               cls=(ButtonT.destructive, 'w-full')) if host and not waiting and not state.finished else None,
        Div(Button(UkIcon('book-open', cls='mr-2 shrink-0'), 'Question deck',
                   cls=(ButtonT.default, 'w-full justify-start'), data_uk_toggle='target: #pack-select'),
            Div(Span(state.wordpack.name if state.wordpack else 'No deck selected', cls='truncate'),
                Span(f'{seen} / {total} seen', cls='shrink-0 tabular-nums'),
                cls=(TextT.muted, 'flex justify-between gap-2 text-sm')),
            cls='space-y-1', data_ui='literallyme-deck'),
        SettingsPopup('Round settings', 'literallyme-round-options',
            Form(LabelInput('Rounds per player', name='rounds_per_player', type='number',
                            min=1, max=MAX_ROUNDS_PER_PLAYER, required=True,
                            value=str(state.rounds_per_player), disabled=not (editable and waiting)),
                 Input(type='hidden', name='rounds_per_player', value=str(state.rounds_per_player))
                 if editable and not waiting else None,
                 SkipSeen(state.skip_seen, editable),
                 Button('Save', type='submit', disabled=not editable, cls=(ButtonT.default, 'w-full')),
                 cls='space-y-3', **post)),
        P(f'Rounds per player · {state.rounds_per_player}' + (' · Unseen only' if state.skip_seen else ''),
          cls=(TextT.muted, 'text-sm')),
        id='literallyme-settings', cls='space-y-3', data_ui='literallyme-settings', **kwargs)


def MainBlock(receiver, lobby: Lobby):
    from .routes import ws_url
    return (*LobbyPage(
        GameShell(Game(receiver, lobby),
                  LobbyTools(receiver, lobby, LiterallyMeSettings(receiver, lobby), show_chat=False)),
        hx_ext='ws', ws_connect=ws_url, user=receiver, no_image=True,
        title=f'Literally Me lobby: {lobby.id}', page=LITERALLYME),
        PackSelectModal())
