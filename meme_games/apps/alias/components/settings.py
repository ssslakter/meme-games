from meme_games.core import *
from meme_games.domain import is_host, LobbyMember
from ..domain import game as gm
from meme_games.apps.word_packs.components import *
import fasthtml.common as fh

def RangeSlider(label: str, value: str, min: int, max: int, step: int, name: str,
                 disabled: bool = False):
    """A native range input, styleable via theme CSS (unlike Franken UI's closed-shadow-DOM Range)."""
    return Div(
        Div(FormLabel(label, fr=name, cls='m-0'),
            Span(value, id=f'{name}-value', cls='text-sm font-medium'),
            cls='flex items-center justify-between'),
        fh.Input(type='range', id=name, name=name, value=value, min=min, max=max, step=step,
                 cls='uk-range', disabled=disabled,
                 _=f"on input set #{name}-value.textContent to my.value"),
        cls='space-y-2')


def SelectEditor(member: LobbyMember, pack, game: gm.GameState) -> FT:
    from ..routes import select_pack
    allowed = is_host(member) and game.can_change_wordpack()
    label = ('Select wordpack' if allowed else
             'Players write the words' if game.config.player_words else
             'Game in progress' if game.in_progress() else 'Must be host to select')
    return WordPackEditor(pack, readonly=True,
                          form_kwargs=dict(hx_post=select_pack, hx_swap='none'),
                          submit_button=Button(label, disabled=not allowed),
                          cls='mg-pack-select-editor',
                          hx_on__after_request="UIkit.modal('#pack-select').hide()")


def PackSelectContents(r: LobbyMember, game_state: gm.GameState) -> FT:
    from ..routes import editor_readonly
    packs = wordpack_manager.get_all(game=gm.ALIAS, metadata_only=True)
    return Div(Div(PacksSelect(packs, editor_readonly, hx_target='#editor', hx_swap='outerHTML'),
                   cls='mg-pack-select-list overflow-auto'),
               SelectEditor(r, game_state.config.wordpack, game_state),
               cls='mg-pack-select-layout')


def PackSelectButton(game: gm.GameState, oob: bool = False) -> FT:
    locked = not game.can_change_wordpack()
    return Button(UkIcon('book-open', cls='mr-2'), 'Select wordpack',
                  cls=(ButtonT.default, 'w-full justify-start'),
                  data_uk_toggle=None if locked else 'target: #pack-select',
                  disabled=locked, id='alias-pack-select',
                  hx_swap_oob='true' if oob else None)


def PackSelectModal(game_state: gm.GameState) -> FT:
    from ..routes import pack_select
    return PackPickerModal(pack_select)


def PackSelect(game_state: gm.GameState) -> FT:
    return Div(PackSelectButton(game_state), PackSelectModal(game_state))

def ConfigLobby(r: LobbyMember, game_state: gm.GameState, oob: bool = False) -> FT:
    from ..routes import update_settings
    config = game_state.config
    editable = is_host(r)

    def check(id: str, name: str, label: str, stored: bool, shown: bool = None, disabled: bool = False):
        # a disabled box is omitted from the submit, so the stored value rides on a hidden input
        locked = disabled or not editable
        post = (dict(hx_post=update_settings, hx_trigger='change', hx_include='closest form', hx_swap='none')
                if editable else {})
        return Div(
            CheckboxX(id=id, name=None if locked else name, checked=stored if shown is None else shown,
                      disabled=locked, **post),
            fh.Input(type='hidden', name=name, value='on') if locked and stored else None,
            FormLabel(label, fr=id, cls='m-0 cursor-pointer'),
            cls='flex items-center gap-2')

    return Div(
        Form(
             RangeSlider('Time limit', value=str(config.time_limit), min=1, max=120, step=1,
                         name='time_limit', disabled=not editable),
             SettingsPopup('Advanced', 'alias-advanced',
                 Div(
                     check('player-words', 'player_words', 'Players write the words',
                           config.player_words, disabled=game_state.in_progress()),
                     check('skip-seen', 'skip_seen', 'Skip words seen by any player', config.skip_seen,
                           disabled=game_state.in_progress()) if not config.player_words else None,
                     check('hide-skipped-words', 'hide_skipped_words', 'Hide skipped words from other players',
                           config.hide_skipped_words, shown=game_state.hides_skipped_words(),
                           disabled=config.player_words),
                     check('player-words-last-word', 'player_words_last_word',
                           'Last word after timer for player-written words',
                           config.player_words_last_word),
                     check('disable-skip', 'disable_skip', 'Disable skip', config.disable_skip),
                     RangeSlider('Word collection time', value=str(config.word_collection_time),
                                 min=10, max=180, step=5, name='word_collection_time', disabled=not editable),
                     LabelInput('Max score', value=str(config.max_score), name='max_score', disabled=not editable),
                     LabelInput('Max teams', value=str(config.max_teams), name='max_teams', disabled=not editable),
                     Button('Update settings', cls=(ButtonT.primary, 'w-full'), type='submit', disabled=not editable),
                     cls='mg-more-settings-body space-y-3 p-3 pt-2')),
             Button("Update settings", cls=(ButtonT.primary, 'w-full'), type='submit', disabled=not editable),
             cls='space-y-3', **(dict(hx_post=update_settings, hx_swap='none') if editable else {})
        ),
        id='alias-config', hx_swap_oob='true' if oob else None,
    )


def HostGameActions(r: LobbyMember, game: gm.GameState):
    from ..routes import pause_game, random_wordpack, shuffle_teams
    if not is_host(r): return None
    waiting = game.state == gm.StateMachine.WAITING_FOR_PLAYERS
    return Div(
        H5('Host controls'),
        Div(
            Button(UkIcon('play' if game.timer.paused else 'pause', cls='mr-2 shrink-0'),
                   'Resume' if game.timer.paused else 'Pause', hx_post=pause_game, hx_swap='none',
                   disabled=not game.can_pause(), cls=(ButtonT.default, 'w-full justify-start px-3 py-2')),
            Button(UkIcon('rotate-ccw', cls='mr-2 shrink-0'), 'Restart', type='button',
                   data_uk_toggle='target: #alias-restart-confirm',
                   cls=(ButtonT.destructive, 'w-full justify-start px-3 py-2')),
            Button(UkIcon('shuffle', cls='mr-2 shrink-0'), 'Shuffle teams', hx_post=shuffle_teams, hx_swap='none',
                   disabled=not waiting or len(game.teams) < 2, cls=(ButtonT.default, 'w-full justify-start px-3 py-2')),
            Button(UkIcon('dices', cls='mr-2 shrink-0'), 'Random wordpack', hx_post=random_wordpack, hx_swap='none',
                   disabled=not game.can_change_wordpack(), id='alias-random-pack',
                   cls=(ButtonT.default, 'w-full justify-start px-3 py-2')),
            cls='grid grid-cols-2 gap-3'),
        id='alias-host-controls', hx_swap_oob='true',
        cls='space-y-4', data_ui='host-game-controls')


def RestartConfirmation() -> FT:
    from ..routes import restart_game
    return Modal(
        DialogClose(),
        P('This resets the game and every score. Teams stay together.'),
        header=ModalTitle('Restart Alias?'),
        footer=Div(
            Button('Cancel', type='button', cls=(ButtonT.default, 'uk-modal-close')),
            Button('Restart', hx_post=restart_game, hx_swap='none', cls=ButtonT.destructive,
                   _="on htmx:afterRequest call UIkit.modal('#alias-restart-confirm').hide()"),
            cls='flex justify-end gap-3'),
        id='alias-restart-confirm', dialog_cls='max-w-md')


def GameContents(r: LobbyMember, game_state: gm.GameState):
    from ..routes import start_game
    match game_state.state:
        case gm.StateMachine.WAITING_FOR_PLAYERS:
            return Button(UkIcon('play', cls='mr-2'), "Start game", cls=(ButtonT.primary, 'px-8 py-3'), hx_post=start_game,
                          disabled=not game_state.can_start()) if is_host(r) else None
        case gm.StateMachine.REVIEWING:
            return P("Waiting for the next round to start")
        case gm.StateMachine.BETWEEN_WORD_ROUNDS:
            return P('Round 2: explanations may contain only one word.', cls=TextT.muted)
        case gm.StateMachine.FINISHED:
            return P("The shared word pack is complete." if game_state.config.player_words else
                     "No unseen words left. Restart to choose another pack.")
        case _: return None


def VoteButton(r: LobbyMember, game: gm.GameState):
    from ..routes import vote, start_round
    between_rounds = game.state == gm.StateMachine.BETWEEN_WORD_ROUNDS
    if between_rounds and not game.team_by_player(r): return None
    if not between_rounds and (game.state not in [gm.StateMachine.REVIEWING, gm.StateMachine.VOTING_TO_START]
                               or game.active_team is None or r not in game.active_team): return None
    btn = Button(cls=(ButtonT.primary, 'px-8 py-3'), hx_swap='none')
    if (game.state == gm.StateMachine.VOTING_TO_START and r == game.active_player and
            game.all_voted(game.active_team)):
        return Div(
            P("Your team is ready. Start when you are.", cls=TextT.muted),
            btn(UkIcon('play', cls='mr-2'), "Start round", hx_post=start_round),
            cls='flex flex-col items-center gap-3')
    voted = game.has_voted(r)
    return btn(UkIcon('rotate-ccw' if voted else 'check', cls='mr-2'),
               "Not ready" if voted else "I'm ready", hx_post=vote.to(voted=not voted),
               data_ui='ready-button', data_ready=str(voted).lower())



def GameControls(r: LobbyMember, game_state: gm.GameState):
    wordpack = game_state.config.wordpack
    if game_state.state in [gm.StateMachine.COLLECTING_WORDS, gm.StateMachine.ROUND_PLAYING, gm.StateMachine.REVIEWING]:
        return None

    return Card(
        GameArt(gm.ALIAS) if game_state.state == gm.StateMachine.WAITING_FOR_PLAYERS else None,
        Div(
            Div(
                P("Game state", cls=TextT.muted),
                H3(str(game_state.state), cls='mg-game-status'),
                data_ui='game-status'),
            Div(
                P("Word pack", cls=TextT.muted),
                P('Players write the words') if game_state.config.player_words else
                (Button(wordpack.name, cls=(ButtonT.default, 'mg-pack-button')) if wordpack else "No pack selected"),
                P(f'Unseen words · {len(game_state.pack_words())}', cls=TextT.muted)
                if is_host(r) and game_state.state == gm.StateMachine.WAITING_FOR_PLAYERS
                and game_state.config.skip_seen and not game_state.config.player_words else None,
                id='alias-pack-name',
                data_uk_toggle='target: #pack-select' if game_state.can_change_wordpack() else None),
            cls='grid gap-6 text-center sm:grid-cols-2'),
        Div(
            P(f'{game_state.active_player.name} is explaining'),
            P(f'{game_state.active_guesser.name} is guessing' if game_state.active_guesser else
              f'Team {list(game_state.teams).index(game_state.active_team.id) + 1} is guessing', cls=TextT.muted),
            cls='text-center') if game_state.state in [gm.StateMachine.VOTING_TO_START,
                                                       gm.StateMachine.BETWEEN_WORD_ROUNDS] else None,
        Div(GameContents(r, game_state), VoteButton(r, game_state),
            cls='flex flex-wrap items-center justify-center gap-4'),
        cls='mg-game-controls w-full', body_cls='space-y-5 p-6',
        data_ui='game-controls',
        id='game-controls'
    )
