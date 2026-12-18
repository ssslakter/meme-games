__all__ = ['WordPack', 'WordPackRepo', 'RoundViews', 'word_key', 'WRONGCHAT_PACK', 'PACK_GAMES',
           'PACK_NAME_MAX', 'PACK_WORD_MAX', 'PACK_WORDS_MAX', 'PACK_UPLOAD_MAX']

from collections.abc import Iterable
from importlib.resources import files

from ...core import *
from ...domain import *

WRONGCHAT_PACK = 'Wrong Chat'
PACK_GAMES = {'alias': 'Alias', 'codenames': 'Codenames', 'hivemind': 'Hive Mind', 'wrongchat': WRONGCHAT_PACK,
              'literallyme': 'Literally Me'}
PACK_NAME_MAX, PACK_WORD_MAX, PACK_WORDS_MAX = 40, 200, 2000
PACK_UPLOAD_MAX = 256 * 1024


def word_key(word: str) -> str:
    return ' '.join(word.casefold().split())


class RoundViews:
    """Remember only new disclosures on each receiver's board, including reconnects.

    A redraw of the same round must not undo a player's manual history cleanup.
    Keep the source ID even if the host selects another pack during review.
    """
    def __init__(self, pack_id: str = ''):
        self.pack_id = pack_id
        self.shown: dict[str, set[str]] = {}

    def record(self, member: LobbyMember | User | None, words: Iterable[str]) -> None:
        if not self.pack_id or not is_player(member): return
        shown = self.shown.setdefault(member.uid, set())
        new = set(words) - shown
        if new:
            DI.get(WordPackRepo).remember(self.pack_id, member.uid, new)
            shown.update(new)


@dataclass
class WordPack(Model):
    _ignore = ('author')

    name: str = 'Empty Pack'
    words_: str = '' # \n separated words
    author: Optional[User] = None
    author_id: str = ''
    id: str = field(default_factory=random_id)
    created_at: dt.datetime = field(default_factory=dt.datetime.now)
    games: str = ''
    tags_: str = ''

    def __post_init__(self) -> None:
        if isinstance(self.words_, list): self.words_ = '\n'.join(self.words_)
    
    @property
    def game_ids(self) -> list[str]:
        return self.games.split(',') if self.games else list(PACK_GAMES)

    def validate_limits(self) -> None:
        if not 1 <= len(self.name) <= PACK_NAME_MAX:
            raise ValueError(f'Pack name must be 1 to {PACK_NAME_MAX} characters')
        lines = self.words
        if len(lines) > PACK_WORDS_MAX:
            raise ValueError(f'A pack can have at most {PACK_WORDS_MAX} entries')
        if any(len(word) > PACK_WORD_MAX for word in lines):
            raise ValueError(f'Each entry must be {PACK_WORD_MAX} characters or fewer')

    def set_games(self, games: list[str]) -> None:
        selected = set(games or PACK_GAMES)
        if selected - PACK_GAMES.keys(): raise ValueError('Unknown game')
        self.games = '' if selected == PACK_GAMES.keys() else ','.join(key for key in PACK_GAMES if key in selected)

    def set_tags(self, tags: list[str]) -> None:
        labels = {}
        for value in tags:
            label = ' '.join(value.split()).lstrip('#').strip()
            if label: labels.setdefault(label.casefold(), label)
        self.tags_ = '\n'.join(labels.values())

    @property
    def tags(self) -> list[str]:
        return (self.tags_ or '').splitlines()

    @property
    def words(self):
        return [word.strip() for word in self.words_.splitlines() if word.strip()]
    
    def get_author_name(self) -> Optional[str]:
        return self.author.name if self.author else None

    
    @classmethod
    def from_cols(cls, cols: dict):
        d = cols2dict(cols)
        if d[cls]['author_id']:
            d[cls]['author'] = User.from_dict(d.pop(User))
        return cls.from_dict(d[cls])


class WordPackRepo(DataRepository[WordPack]):
    def _set_tables(self) -> Any:
        self.wordpacks = self.db.t.wordpacks.create(WordPack.columns(), pk='id', transform=True)
        self.history = self.db.t.seen_words.create(
            dict(uid=str, pack_id=str, word_key=str, word=str),
            pk=('uid', 'pack_id', 'word_key'), if_not_exists=True)
        self.users = self.db.t.user

        self.qry_template = f"""
        select {{columns}}, {mk_aliases(User, self.users)}
        from {self.wordpacks} left join {self.users}
        on {self.wordpacks.c.author_id} = {self.users.c.uid}
        """
        self.catalog_query = self.qry_template.format(columns=', '.join(
            f'{getattr(self.wordpacks.c, column)} as "WordPack.{column}"' for column in ('id', 'name', 'games', 'tags_', 'author_id')
        ))
        self.qry_template = self.qry_template.format(columns=mk_aliases(WordPack, self.wordpacks))
        return self.wordpacks
    
    def __post_init__(self):
        self.init_defaults()

    def remember(self, pack_id: str, uid: str, words: Iterable[str]) -> None:
        rows = [dict(uid=uid, pack_id=pack_id, word_key=word_key(word), word=word)
                for word in words if word.strip()]
        if rows: self.history.insert_all(rows, ignore=True)

    def seen_keys(self, pack_id: str, uids: Iterable[str]) -> set[str]:
        players = list(uids)
        if not players: return set()
        slots = ','.join('?' for _ in players)
        rows = self.db.q(f'select distinct word_key from seen_words where pack_id = ? and uid in ({slots})',
                         [pack_id, *players])
        return {row['word_key'] for row in rows}

    def unseen(self, pack: WordPack, uids: Iterable[str], exclude: Iterable[str] = ()) -> list[str]:
        seen = self.seen_keys(pack.id, uids)
        seen.update(map(word_key, exclude))
        result = []
        for word in pack.words:
            key = word_key(word)
            if key not in seen:
                result.append(word)
                seen.add(key)
        return result

    def seen_words(self, pack_id: str, uid: str) -> list[str]:
        return [row['word'] for row in self.db.q(
            'select word from seen_words where uid = ? and pack_id = ? order by word_key', [uid, pack_id])]

    def seen_counts(self, uid: str) -> dict[str, int]:
        return {row['pack_id']: row['n'] for row in self.db.q(
            'select pack_id, count(*) as n from seen_words where uid = ? group by pack_id', [uid])}

    def forget(self, pack_id: str, uid: str, word: str | None = None) -> None:
        if word is None:
            self.history.delete_where('uid = ? and pack_id = ?', [uid, pack_id])
        else:
            self.history.delete_where('uid = ? and pack_id = ? and word_key = ?', [uid, pack_id, word_key(word)])

    def delete(self, id: str) -> None:
        super().delete(id)
        self.history.delete_where('pack_id = ?', [id])
        
    def get_all(self, offset: int = 0, limit: int = -1, game: str = '',
                *, metadata_only: bool = False) -> list[WordPack]:
        query = self.catalog_query if metadata_only else self.qry_template
        args = []
        if game:
            query += " where coalesce(games, '') = '' or instr(',' || games || ',', ',' || ? || ',') > 0"
            args.append(game)

        query += ' order by wordpacks.created_at desc limit ? offset ?'
        return [WordPack.from_cols(row) for row in self.db.q(query, [*args, limit, offset])]

    def tag_names(self) -> list[str]:
        names = {}
        for row in self.db.q("select distinct tags_ from wordpacks where tags_ != ''"):
            for name in row['tags_'].splitlines():
                names.setdefault(name.casefold(), name)
        return sorted(names.values(), key=str.casefold)

    def get_by_id(self, id: str, game: str = '') -> WordPack | None:
        if not id or id not in self.table: return None
        pack = WordPack.from_dict(self.table.get(id))
        return pack if not game or game in pack.game_ids else None

    def find(self, name: str) -> Optional[WordPack]:
        '''Finds a wordpack by its name.'''
        res = self.db.q(f"{self.qry_template} where {self.table.c.name} like ?", [name])
        return WordPack.from_cols(res[0]) if res else None
    

    def init_defaults(self) -> None:
        '''Seed the built-in word list and game decks.
        A pack the user has edited (it has an author) is left alone.'''
        data = files('meme_games.apps.word_packs').joinpath('data')
        for name, fname, games in (
            ('Default', 'default.txt', 'alias,codenames'),
            ('Prompts', 'prompts.txt', 'hivemind'),
            ('Topics', 'topics.txt', 'hivemind'),
            (WRONGCHAT_PACK, 'wrongchat.txt', 'wrongchat'),
            (PACK_GAMES['literallyme'], 'literallyme.txt', 'literallyme'),
        ):
            words = data.joinpath(fname).read_text(encoding='utf-8')
            pack = self.find(name)
            if not pack:
                self.upsert(WordPack(name=name, words_=words, games=games))
            elif not pack.author_id and (pack.words_ != words or pack.games != games):
                pack.games = games
                pack.words_ = words
                self.upsert(pack)
