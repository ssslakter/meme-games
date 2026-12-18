from ..shared.utils import register_route
from .components import *
from .domain import PACK_NAME_MAX, PACK_UPLOAD_MAX, PACK_WORD_MAX, PACK_WORDS_MAX

rt = APIRouter("/word_packs")
register_route(rt)

# ---------------------------------#
# ------------- Routes ------------#
# ---------------------------------#


def words_from_upload(raw: bytes) -> str:
    '''Word lists arrive as UTF-8, UTF-16 (Notepad "Unicode"), or Windows-1251.'''
    try:
        if raw.startswith((b'\xff\xfe', b'\xfe\xff')): return raw.decode('utf-16')
        try: return raw.decode('utf-8-sig')
        except UnicodeDecodeError: return raw.decode('cp1251')
    except UnicodeDecodeError: raise HTTPException(400, 'Could not read that file as text') from None


@rt("/upload", methods=["post"])
async def upload(file: UploadFile = None) -> Any:
    # Clearing the file input after a successful upload fires `change` again in
    # some browsers, with no filename. Swapping that into the editor wipes the
    # pack the user was about to save.
    if not isinstance(file, UploadFile) or not file.filename: return
    raw = await file.read(PACK_UPLOAD_MAX + 1)
    if len(raw) > PACK_UPLOAD_MAX: raise HTTPException(413, 'Word pack file is too large')
    words = words_from_upload(raw)
    _check_pack('', words, named=False)
    name = (file.filename.rsplit('.', 1)[0] or 'wordpack')[:PACK_NAME_MAX]
    pack = WordPack(name=name, words_=words)
    return WordPackEditor(pack, hx_swap_oob='true')


def _check_pack(name: str, words: str, named: bool = True) -> None:
    if named and (not name or len(name) > PACK_NAME_MAX):
        raise HTTPException(400, f'Pack name must be 1 to {PACK_NAME_MAX} characters')
    lines = [word.strip() for word in words.splitlines() if word.strip()]
    if len(lines) > PACK_WORDS_MAX: raise HTTPException(400, f'A pack can have at most {PACK_WORDS_MAX} entries')
    if any(len(word) > PACK_WORD_MAX for word in lines):
        raise HTTPException(400, f'Each entry must be {PACK_WORD_MAX} characters or fewer')


def listing(sess: dict, title: str, game: str, source: str) -> FT:
    packs = wordpack_manager.get_all(game=game, metadata_only=True)
    uid = sess.get('uid')
    if source == 'mine': packs = [p for p in packs if p.author_id == uid]
    if source == 'community': packs = [p for p in packs if p.author_id]
    if source == 'builtin': packs = [p for p in packs if not p.author_id]

    query = title.strip().casefold()
    if query:
        if query.startswith('#'):
            packs = [p for p in packs if query[1:] in {t.casefold() for t in p.tags}]
        else:
            packs = [p for p in packs if any(query in value.casefold()
                                             for value in (p.name, p.get_author_name() or '', *p.tags))]
    return Packs(packs, uid)


@rt.get('/history')
def history(sess: dict, id: str):
    return PackHistory(id, wordpack_manager.seen_words(id, sess['uid']))


@rt.post('/forget_word')
def forget_word(sess: dict, id: str, word: str):
    wordpack_manager.forget(id, sess['uid'], word)
    return history(sess, id)


@rt.post('/clear_history')
def clear_history(sess: dict, id: str):
    wordpack_manager.forget(id, sess['uid'])
    return history(sess, id)


@rt("/delete", methods=["post"])
def delete(sess: dict, id: str, title: str = '', game: str = '', source: str = '',
           editing: str = '') -> Any:
    pack = wordpack_manager.get_by_id(id)
    if not pack or pack.author_id != sess.get('uid'):
        raise HTTPException(403, 'You can only delete your own wordpacks')
    wordpack_manager.delete(id)
    updated = listing(sess, title, game, source)(hx_swap_oob='true')
    if editing == id: return WordPackEditor(hx_swap_oob='true'), updated
    return updated


@rt.post
def save(sess: dict, name: str, words: str, id: str = '', games: list[str] = None, tags: list[str] = None,
         title: str = '', game: str = '', source: str = '') -> Any:
    id = id or random_id()
    author = user_manager.get(sess.get('uid'))
    existing = wordpack_manager.get_by_id(id)
    if not author or existing and existing.author_id != author.uid:
        raise HTTPException(403, 'You can only edit your own wordpacks')

    selected = set(games or PACK_GAMES)
    if selected - PACK_GAMES.keys(): raise HTTPException(400, 'Unknown game')
    name = ' '.join(name.split())
    _check_pack(name, words)
    pack = existing or WordPack(id=id, author_id=author.uid)
    pack.name, pack.words_ = name, words
    pack.games = '' if selected == PACK_GAMES.keys() else ','.join(key for key in PACK_GAMES if key in selected)

    labels = {}
    for value in tags or []:
        label = ' '.join(value.split()).lstrip('#').strip()
        if label: labels.setdefault(label.casefold(), label)
    pack.tags_ = '\n'.join(labels.values())
    wordpack_manager.upsert(pack)
    return WordPackEditor(pack, hx_swap_oob='true'), listing(sess, title, game, source)(hx_swap_oob='true')


@rt
def new_creation() -> FT:
    return WordPackEditor(WordPack(name=''), hx_swap_oob='true')


@rt
def index(sess: dict, pack_id: str = None) -> Any:
    pack = wordpack_manager.get_by_id(pack_id)
    readonly = bool(pack and pack.author_id != sess.get('uid'))

    return LobbyPage(
        Div(Div(H2('Word packs'),
                Button(UkIcon('plus'), 'New pack', hx_post=new_creation, hx_swap='none',
                       cls=(ButtonT.primary, 'gap-2')),
                cls='mg-pack-header'),
            Div(Card(LibraryFilters(), listing(sess, '', '', ''), body_cls='space-y-4 p-5', cls='mg-panel'),
                Card(PackUpload(), WordPackEditor(pack, readonly=readonly, disable_submit=readonly),
                     body_cls='p-5', cls='mg-panel'),
                cls='mg-pack-columns'),
            cls='mg-pack-library'),
        title='Word packs', no_image=True, page='word-packs')


@rt
def editor(sess: dict, id: str) -> FT:
    pack = wordpack_manager.get_by_id(id)
    readonly = bool(pack and pack.author_id != sess.get('uid'))
    return WordPackEditor(pack, readonly=readonly, disable_submit=readonly, hx_swap_oob='true')


@rt
def search(sess: dict, title: str = '', game: str = '', source: str = '') -> FT:
    return listing(sess, title, game, source)
