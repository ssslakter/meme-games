__all__ = ['WordPack', 'WordPackRepo', 'WRONGCHAT_PACK', 'PACK_GAMES']

from importlib.resources import files

from ...core import *
from ...domain import *

WRONGCHAT_PACK = 'Wrong Chat'
PACK_GAMES = {'alias': 'Alias', 'codenames': 'Codenames', 'hivemind': 'Hive Mind', 'wrongchat': WRONGCHAT_PACK}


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
        ):
            words = data.joinpath(fname).read_text(encoding='utf-8')
            pack = self.find(name)
            if not pack:
                self.upsert(WordPack(name=name, words_=words, games=games))
            elif not pack.author_id and (pack.words_ != words or pack.games != games):
                pack.games = games
                pack.words_ = words
                self.upsert(pack)
