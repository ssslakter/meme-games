import json
import fasthtml.common as fh

from meme_games.core import *
from .domain import PACK_GAMES, PACK_NAME_MAX, WordPackRepo, UserManager, WordPack
from ..shared import *

wordpack_manager = DI.get(WordPackRepo)
user_manager = DI.get(UserManager)


def LibraryFilters() -> FT:
    from .routes import search

    return Form(
        Input(type='search', name='title', placeholder='Search by name, author or tag',
              aria_label='Search by name, author or tag', autocomplete='off'),
        Div(fh.Select(fh.Option('All games', value=''),
                      *[fh.Option(title, value=key) for key, title in PACK_GAMES.items()],
                      name='game', aria_label='Game', cls='uk-select'),
            fh.Select(fh.Option('All authors', value=''), fh.Option('Community', value='community'),
                      fh.Option('My packs', value='mine'), fh.Option('Built-in', value='builtin'),
                      name='source', aria_label='Author', cls='uk-select'),
            cls='grid grid-cols-2 gap-3'),
        id='packs_search', hx_post=search, hx_target='#packs_list', hx_swap='outerHTML',
        hx_trigger='input changed delay:200ms, change, submit', hx_sync='this:replace', cls='space-y-3')


def PackUpload() -> FT:
    from .routes import upload

    return Form(
        fh.Label(UkIcon('upload-cloud', width=30, height=30),
                 Span(Span('Import .txt', cls='font-semibold'),
                      Span('Drop a file here or click to browse', cls='text-sm text-muted-foreground'),
                      cls='grid gap-1'),
                 fh.Input(type='file', name='file', accept='.txt,text/plain', aria_label='Import .txt'),
                 cls='mg-wordpack-upload'),
        hx_trigger='change', hx_swap='none', hx_post=upload, enctype='multipart/form-data',
        hx_on__after_request='this.reset()')


def CustomTags(pack: WordPack) -> FT | None:
    if not pack.tags: return None
    return Span(*[Span(f'#{tag}', cls='mg-pack-tag mg-custom-tag') for tag in pack.tags],
                cls='flex flex-wrap gap-1')


def GameTags(pack: WordPack) -> FT:
    labels = ['All games'] if not pack.games else [PACK_GAMES[g] for g in pack.game_ids if g in PACK_GAMES]
    return Span(*[Span(label, cls='mg-pack-tag') for label in labels], CustomTags(pack),
                cls='flex flex-wrap gap-1')


def SkipSeen(checked: bool, editable: bool, **kwargs: Any) -> FT:
    return fh.Label(CheckboxX(name='skip_seen', value='1', checked=checked, disabled=not editable,
                              cls='shrink-0', **kwargs),
                    'Skip words seen by any player', cls='flex items-center gap-2 text-sm')


def PackHistory(pack_id: str, words: list[str]) -> tuple:
    from .routes import forget_word, clear_history
    return (
        Summary(f'My history · {len(words)}', cls='cursor-pointer font-medium'),
        Div(*[Div(Span(word, cls='min-w-0 break-words'),
                  Button('Forget', type='button', hx_post=forget_word.to(id=pack_id),
                         hx_vals=json.dumps({'word': word}), hx_target='closest details',
                         cls=(ButtonT.ghost, 'shrink-0 text-sm')),
                  cls='flex items-center justify-between gap-2') for word in words],
            cls='max-h-60 overflow-y-auto divide-y') if words else None,
        Button('Clear my history for this pack', type='button', hx_post=clear_history.to(id=pack_id),
               hx_target='closest details', hx_confirm='Forget all words you have seen in this pack?',
               cls=(ButtonT.default, 'my-2 text-sm')) if words else None)


def PackRow(pack: WordPack, author_id: str, count: int) -> FT:
    from .routes import editor, delete, history
    mine = bool(author_id and pack.author_id == author_id)

    return Div(
        fh.Button(Span(Span(pack.name, cls='font-semibold'), GameTags(pack), cls='flex flex-wrap items-center gap-2'),
                  Span(pack.get_author_name() or 'Built-in', cls='text-sm text-muted-foreground'),
                  type='button', hx_post=editor.to(id=pack.id), hx_swap='none', cls='mg-pack-row-main'),
        Button(UkIcon('trash', width=17, height=17), type='button', aria_label=f'Delete {pack.name}',
               hx_post=delete.to(id=pack.id), hx_swap='none', hx_include='#packs_search, #editor [name=editing]',
               hx_confirm=f'Delete “{pack.name}”? This cannot be undone.',
               cls=(ButtonT.ghost, 'shrink-0')) if mine else None,
        Details(Summary(f'My history · {count}', cls='cursor-pointer font-medium'),
                hx_get=history.to(id=pack.id), hx_trigger='toggle once', hx_target='this',
                cls='w-full min-w-0 px-3 pb-3 text-sm') if count else None,
        cls='mg-pack-row')


def Packs(wordpacks: list[WordPack], author_id: str = '') -> FT:
    counts = wordpack_manager.seen_counts(author_id)
    return Div(*[PackRow(pack, author_id, counts.get(pack.id, 0)) for pack in wordpacks],
               P('No matching packs. Try another name or filter.', cls=TextT.muted) if not wordpacks else None,
               id='packs_list', aria_live='polite')


def TagField(name: str, title: str, options: dict[str, str], selected: list[str], placeholder: str) -> FT:
    return Div(
        fh.Label(title, fr=f'pack-{name}', cls='font-medium'),
        Div(Div(*[fh.Input(type='hidden', name=name, value=value) for value in selected],
                cls='mg-tag-chips'),
            fh.Input(id=f'pack-{name}', type='text', autocomplete='off', placeholder=placeholder,
                     role='combobox', aria_autocomplete='list', aria_expanded='false',
                     aria_controls=f'pack-{name}-choices'),
            UkIcon('chevron-down', width=16, height=16),
            cls='mg-tag-control'),
        Div(role='listbox', id=f'pack-{name}-choices', hidden=True, cls='mg-tag-menu'),
        cls='mg-tag-field', data_field=name, data_options=json.dumps(list(options.items())))


def GameOptions(pack: WordPack) -> FT:
    tags = wordpack_manager.tag_names()
    return Div(
        TagField('games', 'Available in', PACK_GAMES, pack.game_ids if pack.games else [], 'All games'),
        TagField('tags', 'Tags', {t: t for t in tags}, pack.tags, 'Find or create a tag'),
        P('Wrong Chat needs two questions per line separated by |.', cls='text-sm text-muted-foreground'),
        cls='grid gap-3')


def WordPackEditor(wp: WordPack | None = None, readonly: bool = False, disable_submit: bool = False,
                   submit_button: FT | None = None, form_kwargs: dict | None = None, **kwargs: Any) -> FT:
    from .routes import save
    button = submit_button or Button('Save', cls=(ButtonT.primary, 'w-full'), disabled=disable_submit)
    editor = Div(id=kwargs.pop('id', 'editor'), cls=classes('mg-word-pack-editor', kwargs.pop('cls', '')),
                 data_ui='word-pack-editor', **kwargs)
    if not wp:
        return editor(P('Select a pack to view its words, or create one.', cls=TextT.muted))

    return editor(
        Div(H4(wp.name or 'New pack', cls='truncate'), Span(f'Entries · {len(wp.words)}', cls='shrink-0 text-sm mg-pack-count'),
            cls='flex items-center justify-between gap-2 mb-3'),
        Form(
            fh.Input(type='hidden', name='id', value=wp.id),
            fh.Input(type='hidden', name='editing', value=wp.id) if not form_kwargs else None,
            Input(type='text', name='name', value=wp.name, required=True, aria_label='Pack name',
                  placeholder='Pack name', maxlength=PACK_NAME_MAX) if not readonly else None,
            GameTags(wp) if readonly else GameOptions(wp),
            TextArea(wp.words_, cls='resize-y whitespace-pre', name='words', required=True,
                     aria_label='Words', placeholder='One entry per line', rows=9, readonly=readonly),
            button, cls='flex flex-col gap-3',
            **(form_kwargs or dict(hx_post=save, hx_swap='none', hx_include='#packs_search'))))


def PackPickerModal(route: Any, title: str = 'Wordpack selection', modal_id: str = 'pack-select') -> FT:
    return Modal(
        Div(ModalTitle(title), DialogClose(), cls='pr-10'),
        Div(P('Loading wordpacks…', cls=TextT.muted), id=f'{modal_id}-content'),
        id=modal_id, hx_get=route, hx_trigger='shown', hx_target=f'#{modal_id}-content',
        hx_swap='innerHTML', cls='mg-pack-select-modal', body_cls='space-y-4')


def PickerSearch(*rows: FT, list_id: str = 'packs_select') -> FT:
    return Div(Input(type='search', placeholder='Search by name, author or tag',
                     aria_label='Search by name, author or tag', cls='mg-picker-search'),
               *rows, P('No matching packs', cls='mg-no-packs text-sm'), cls='mg-picker-results', id=list_id)


def PackSelectLayout(packs: list[WordPack], route: Any, editor: FT, *,
                     list_id: str = 'packs_select', target: str = '#editor') -> FT:
    '''Pack list beside the readonly editor. Each game decides when a pick is allowed.'''
    return Div(Div(PacksSelect(packs, route, list_id=list_id, hx_target=target, hx_swap='outerHTML'),
                   cls='mg-pack-select-list overflow-auto'),
               editor, cls='mg-pack-select-layout')


def PacksSelect(wordpacks: list[WordPack], route_with_id: Any, list_id: str = 'packs_select', **kwargs: Any) -> FT:
    return PickerSearch(*[
        fh.Button(Span(pack.name, cls='font-semibold'),
                  Span(pack.get_author_name() or 'Built-in', cls='text-sm text-muted-foreground'),
                  CustomTags(pack), type='button', hx_get=route_with_id.to(id=pack.id), cls='mg-pack-row-main', **kwargs)
        for pack in wordpacks], list_id=list_id)
