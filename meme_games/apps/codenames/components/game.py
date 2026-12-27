from meme_games.core import *
from meme_games.domain import *
from meme_games.apps.shared import *
from meme_games.apps.shared.spectators import register_game_view
from meme_games.apps.user import UserInfo
from meme_games.apps.word_packs.components import (PackPickerModal, PackSelectLayout, SkipSeen,
                                                   WordPackEditor, wordpack_manager)

from ..domain import *

Lobby = Lobby[CodenamesState]


TEAM_STYLE = {
    TeamColor.RED: 'border-red-300/70 bg-red-50/70 dark:border-red-900 dark:bg-red-950/25',
    TeamColor.BLUE: 'border-blue-300/70 bg-blue-50/70 dark:border-blue-900 dark:bg-blue-950/25',
}

CARD_STYLE = {
    CardColor.RED: 'border-red-500 bg-red-100 text-red-950 dark:bg-red-950 dark:text-red-50',
    CardColor.BLUE: 'border-blue-500 bg-blue-100 text-blue-950 dark:bg-blue-950 dark:text-blue-50',
    CardColor.NEUTRAL: 'border-stone-400 bg-stone-100 text-stone-950 dark:bg-stone-800 dark:text-stone-50',
    CardColor.BOMB: 'border-slate-950 bg-slate-900 text-white',
}


def TeamPanel(reciever: LobbyMember | User, lobby: Lobby, team: TeamColor):
    from ..routes import join_team, toggle_spymaster
    state: CodenamesState = lobby.state
    members = [lobby.members[uid] for uid in state.team_uids(team) if uid in lobby.members]
    mine = isinstance(reciever, LobbyMember) and state.team_of(reciever) == team
    return Card(
        Div(H4(f'{team.value.title()} team', cls='mg-codenames-team-name'),
            Span(len(members), cls='mg-codenames-team-count tabular-nums'),
            cls='mg-codenames-team-head flex items-center justify-between'),
        Div(*[
            Div(
                UserInfo(reciever, member.user,
                         member.is_connected, member.is_host,
                         avatar_cls='h-12 w-12'),
                Span('Spymaster', cls='rounded-full border px-2 py-1 text-xs') if member.uid in state.spymasters else None,
                cls='flex items-center justify-between gap-2')
            for member in members], cls='space-y-3'),
        Button('Switch here' if state.team_of(reciever) else 'Join team',
               hx_post=join_team.to(team=team.value), hx_swap='none', cls=(ButtonT.default, 'w-full'))
            if state.phase == GamePhase.WAITING and isinstance(reciever, LobbyMember) and not mine else None,
        Button(UkIcon('eye', cls='mr-2'),
               'Become operative' if reciever.uid in state.spymasters else 'Become spymaster',
               hx_post=toggle_spymaster, hx_swap='none', cls=(ButtonT.default, 'w-full'))
            if state.phase == GamePhase.WAITING and mine else None,
        cls=f'mg-game-card mg-codenames-team {TEAM_STYLE[team]}', body_cls='space-y-4 p-4',
        data_ui='codenames-team', data_team=team.value)


def LogLine(entry: LogEntry):
    team = Span(entry.team, cls='mg-log-team') if entry.team else None
    word = Span(f'"{entry.word}"', cls='mg-log-word')
    match entry.kind:
        case 'start': body = (team, ' opens the game')
        case 'turn': body = (team, ' is up')
        case 'timeout': body = (team, ' ran out of time')
        case 'win': body = (team, ' wins')
        case 'clue': body = (team, ' clue ', word, Span(entry.number, cls='mg-log-number'))
        case 'reveal': body = (team, ' opened ', word, ' — ',
                               Span(entry.card, cls='mg-log-card', data_card=entry.card))
        case _: body = (team, f' {entry.kind}')
    return P(*body, cls='mg-log-line', data_team=entry.team, data_ui='codenames-log-line')


def EventLog(state: CodenamesState, **kwargs: Any) -> FT:
    '''The public sequence of play. Only cards already turned over are named with a colour.'''
    return Card(
        H5('Event log'),
        Div(*([LogLine(entry) for entry in reversed(state.log)]
              or [P('Nothing yet.', cls=TextT.muted)]),
            cls='mg-codenames-log overflow-y-auto', data_ui='codenames-log'),
        id='codenames-log', cls='mg-panel mg-codenames-log-panel', body_cls='space-y-2 p-4',
        hidden=state.phase == GamePhase.WAITING, **kwargs)


def TeamsRail(reciever: LobbyMember | User, lobby: Lobby) -> FT:
    return PlayerRail(
        reciever, lobby,
        Div(H3('Teams'),
            TeamPanel(reciever, lobby, TeamColor.RED),
            TeamPanel(reciever, lobby, TeamColor.BLUE),
            cls='space-y-4'),
        cls='mg-codenames-teams', data_ui='codenames-teams')


def BoardCard(reciever: LobbyMember | User, state: CodenamesState, card: WordCard):
    from ..routes import vote_card
    uid = reciever.uid
    known = card.revealed or uid in state.spymasters or state.phase == GamePhase.FINISHED
    visible_color = card.color if known else None
    clickable = (isinstance(reciever, LobbyMember) and state.phase == GamePhase.GUESSING and
                 state.team_of(reciever) == state.turn and uid not in state.spymasters and not card.revealed)
    classes = CARD_STYLE[visible_color] if visible_color else 'border-border bg-card hover:border-primary/60'
    voters = state.voters(card.id)
    committing = state.consensus() == card.id
    content = (Span(card.word, cls='mg-word-label text-lg font-semibold'),
               Span(visible_color.value if visible_color else '', cls='text-xs uppercase opacity-60'),
               Div(*[Span(cls='mg-vote-dot', data_mine=str(voter == uid).lower()) for voter in voters],
                   cls='mg-vote-dots') if voters else None)
    return Div(
        *content,
        cls=f'mg-game-card mg-word-card flex aspect-[5/3] min-w-0 flex-col items-center justify-center gap-1 border p-3 text-center shadow-sm transition-colors {classes}'
            + (' cursor-pointer' if clickable else ''),
        data_ui='word-card', data_card=card.id,
        data_color=visible_color.value if visible_color else 'hidden',
        data_revealed=str(card.revealed).lower(),
        data_votes=str(len(voters)) if voters else None,
        data_commit='true' if committing else None,
        style=f'--mg-commit:{COMMIT_SECONDS}s' if committing else None,
        role='button' if clickable else None, tabindex='0' if clickable else None,
        hx_post=vote_card.to(card_id=card.id) if clickable else None,
        hx_swap='none' if clickable else None)


def CluePanel(reciever: LobbyMember | User, state: CodenamesState):
    from ..routes import end_turn, start_game, submit_clue
    if state.phase == GamePhase.FINISHED:
        return Card(H2(f'{state.winner.value.title()} team wins!'), P('The host can restart from game settings.'),
                    cls='mg-panel text-center', body_cls='space-y-3 p-5', data_ui='game-result')
    if state.phase == GamePhase.WAITING:
        status = 'Each team needs at least two players and exactly one spymaster.'
        if state.skip_seen and is_host(reciever):
            status += f' Unseen words · {len(state._words())} (25 required).'
        return WaitingCard(CODENAMES, 'Codenames', status,
                           start_game if is_host(reciever) else None, ready=state.can_start())
    mine = state.team_of(reciever)
    is_spymaster = reciever.uid in state.spymasters
    if state.phase == GamePhase.CLUE:
        if mine == state.turn and is_spymaster:
            return Form(
                LabelInput('Clue', name='clue', required=True, autocomplete='off',
                           placeholder='one or more words'),
                LabelInput('Number', name='number', type='number', min=1, max=9, value='1', required=True),
                Button(UkIcon('send', cls='mr-2'), 'Give clue', cls=ButtonT.primary),
                hx_post=submit_clue, hx_swap='none', cls='grid items-end gap-3 sm:grid-cols-[1fr_8rem_auto]')
        return P(f'Waiting for the {state.turn.value} spymaster to give a clue.', cls=TextT.muted)
    remaining = (None if state.unlimited_guesses else
                 f'{max(state.guesses_left, 0)} guesses remaining')
    return Div(
        Div(P('Clue', cls=TextT.muted), H2(f'{state.clue} · {state.clue_number}'),
            P(remaining, cls=TextT.muted) if remaining else None, cls='text-center'),
        Button('End guessing', hx_post=end_turn, hx_swap='none', cls=ButtonT.default)
            if mine == state.turn and not is_spymaster else None,
        cls='flex flex-wrap items-center justify-center gap-5')


def Board(reciever: LobbyMember | User, state: CodenamesState):
    state.views.record(reciever, state.board_words)
    if state.phase == GamePhase.WAITING: return CluePanel(reciever, state)
    remaining = {team: sum(not card.revealed and card.color == team.card_color for card in state.board)
                 for team in TeamColor}
    return Div(
        Card(
            Div(
                Div(P('Turn', cls=TextT.muted),
                    H3(state.turn.value.title() if state.turn else 'Game over',
                       cls='mg-codenames-turn', data_team=state.turn.value if state.turn else None)),
                CircleTimer(state.timer.time, total=state.timer.total, paused=state.timer.paused)
                    if state.turn_seconds() else None,
                Div(*[Span(f'{team.value.title()} {remaining[team]}',
                           cls='mg-codenames-remaining', data_team=team.value) for team in TeamColor],
                    cls='flex gap-4'),
                cls='mg-codenames-status flex items-center justify-between gap-3'),
            CluePanel(reciever, state), cls='mg-panel', body_cls='space-y-5 p-5'),
        Div(*[BoardCard(reciever, state, card) for card in state.board],
            cls='mg-codenames-board grid gap-3', data_ui='codenames-board'),
        cls='mg-codenames-stage min-w-0 space-y-5')


def SelectEditor(member: LobbyMember | User, pack, state: CodenamesState) -> FT:
    from ..routes import select_pack
    waiting = state.phase == GamePhase.WAITING
    allowed = is_host(member) and waiting
    label = ('Select wordpack' if allowed else
             'Game in progress' if not waiting else 'Must be host to select')
    return WordPackEditor(pack, readonly=True,
                          form_kwargs=dict(hx_post=select_pack, hx_swap='none'),
                          submit_button=Button(label, disabled=not allowed),
                          cls='mg-pack-select-editor',
                          hx_on__after_request="UIkit.modal('#pack-select').hide()")


def PackSelectContents(member: LobbyMember | User, state: CodenamesState) -> FT:
    from ..routes import editor_readonly
    return PackSelectLayout(wordpack_manager.get_all(game=CODENAMES, metadata_only=True), editor_readonly,
                            SelectEditor(member, state.wordpack, state))


def PackSelectButton(state: CodenamesState, **kwargs: Any) -> FT:
    '''Opens the pack browser for every member. Picking one stays host-only, inside the modal.'''
    name = state.wordpack.name if state.wordpack else 'No pack selected'
    return Div(
        Button(UkIcon('book-open', cls='mr-2 shrink-0'), 'Wordpacks',
               cls=(ButtonT.default, 'w-full justify-start'),
               data_uk_toggle='target: #pack-select'),
        P(name, cls=(TextT.muted, 'truncate text-sm'), data_ui='codenames-wordpack'),
        id='codenames-pack-select', cls='space-y-1', data_ui='codenames-pack-select', **kwargs)


def PackSelectModal() -> FT:
    from ..routes import pack_select
    return PackPickerModal(pack_select)


def HostSettings(reciever, lobby, oob=False):
    from ..routes import pause_game, restart_game, shuffle_teams, update_settings
    state: CodenamesState = lobby.state
    host = is_host(reciever)
    waiting = state.phase == GamePhase.WAITING
    post = (dict(enctype='application/x-www-form-urlencoded', hx_post=update_settings, hx_swap='none')
            if host else {})
    timing = ' · '.join(f'{name} {value}s' if value else f'{name} untimed'
                        for name, value in [('Clue', state.clue_seconds), ('Guess', state.guess_seconds)])
    guesses = 'Unlimited guesses' if state.unlimited_guesses else 'Limited guesses'
    return Div(
        Div(SettingsPopup('Turn settings', 'codenames-turn-options',
            Form(
                LabelInput('Clue seconds (0 = no limit)', name='clue_seconds', type='number', min=0, max=SECONDS_MAX,
                           value=str(state.clue_seconds), disabled=not host),
                LabelInput('Guess seconds (0 = no limit)', name='guess_seconds', type='number', min=0, max=SECONDS_MAX,
                           value=str(state.guess_seconds), disabled=not host),
                Div(
                    CheckboxX(id='unlimited-guesses', name='unlimited_guesses', value='1',
                              checked=state.unlimited_guesses, cls='shrink-0', disabled=not host),
                    FormLabel('Unlimited guesses', fr='unlimited-guesses', cls='m-0 cursor-pointer'),
                    cls='flex items-center gap-2'),
                P('Off: guessing stops after the clue number, plus one. First round runs twice as long.',
                  cls=(TextT.muted, 'text-sm')),
                SkipSeen(state.skip_seen, host and waiting),
                Button('Update settings', cls=(ButtonT.primary, 'w-full'), disabled=not host),
                cls='space-y-3', **post)),
            P(f'{timing} · {guesses}', cls=(TextT.muted, 'text-sm mt-1'))),
        H5('Host controls') if host else None,
        Div(
            Button(UkIcon('play' if state.timer.paused else 'pause', cls='mr-2 shrink-0'),
                   'Resume' if state.timer.paused else 'Pause', hx_post=pause_game, hx_swap='none',
                   disabled=not state.turn_seconds(),
                   cls=(ButtonT.default, 'w-full justify-start px-3 py-2')),
            Button(UkIcon('shuffle', cls='mr-2 shrink-0'), 'Shuffle teams', hx_post=shuffle_teams, hx_swap='none',
                   disabled=not waiting or not state.players,
                   cls=(ButtonT.default, 'w-full justify-start px-3 py-2')),
            Button(UkIcon('rotate-ccw', cls='mr-2 shrink-0'), 'Restart', hx_post=restart_game, hx_swap='none',
                   hx_confirm='Restart Codenames and keep the current teams?',
                   cls=(ButtonT.destructive, 'w-full justify-start px-3 py-2')),
            cls='grid grid-cols-2 gap-3') if host else None,
        id='codenames-host-controls', hx_swap_oob='true' if oob else None,
        cls='space-y-4', data_ui='codenames-host-controls')


def Game(reciever: LobbyMember | User, lobby: Lobby, **kwargs):
    state: CodenamesState = lobby.state
    return Div(
        TeamsRail(reciever, lobby),
        Board(reciever, state),
        id='game', cls=stringify(('mg-game mg-player-layout mg-game-codenames grid min-w-0 items-start gap-6 lg:grid-cols-[20rem_minmax(0,1fr)]', kwargs.pop('cls', ''))),
        data_ui='game', data_game=CODENAMES, data_phase=state.phase.value, **kwargs)


def Page(reciever: LobbyMember | User, lobby: Lobby):
    from ..routes import ws_url
    # the modal sits beside the page: .mg-page's stacking context paints it under the navbar
    return (*LobbyPage(
        GameShell(Game(reciever, lobby),
                  LobbyTools(reciever, lobby, PackSelectButton(lobby.state), HostSettings(reciever, lobby),
                             show_chat=False, extra=EventLog(lobby.state))),
        hx_ext='ws', ws_connect=ws_url, no_image=True, user=reciever,
        title=f'Codenames lobby: {lobby.id}', page='codenames'),
        PackSelectModal())


def CodenamesView(reciever: LobbyMember | User, lobby: Lobby, **kwargs):
    return (Game(reciever, lobby, **kwargs),
            EventLog(lobby.state, hx_swap_oob='true'),
            PackSelectButton(lobby.state, hx_swap_oob='true'),
            HostSettings(reciever, lobby, oob=True))


register_game_view(CODENAMES, CodenamesView)
