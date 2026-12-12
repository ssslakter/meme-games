__all__ = ['WordPack', 'WordPackRepo', 'WRONGCHAT_PACK']

from importlib.resources import files

from ...core import *
from ...domain import *

WRONGCHAT_PACK = 'Wrong Chat'

@dataclass
class WordPack(Model):
    _ignore = ('author')

    name: str = 'Empty Pack'
    words_: str = '' # \n separated words
    author: Optional[User] = None
    author_id: str = ''
    id: str = field(default_factory=random_id)
    created_at: dt.datetime = field(default_factory=dt.datetime.now)
    
    def __post_init__(self):
        if isinstance(self.words_, list): self.words_ = '\n'.join(self.words_)
    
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
    def _set_tables(self):
        self.wordpacks = self.db.t.wordpacks.create(WordPack.columns(), pk='id', transform=True)
        self.users = self.db.t.user

        self.qry_template = f"""
        select {mk_aliases(WordPack, self.wordpacks)},
        {mk_aliases(User, self.users)}
        from {self.wordpacks} left join {self.users}
        on {self.wordpacks.c.author_id} = {self.users.c.uid}
        """
        return self.wordpacks
    
    def __post_init__(self):
        self.init_defaults()
        
    def get_all(self, offset: int = 0, limit: int = 100):
        qry = f"{self.qry_template} limit {limit} offset {offset}"
        return list(map(WordPack.from_cols, self.db.q(qry)))
    
    
    def get_by_id(self, id: str):
        if id not in self.table: return None
        return WordPack.from_dict(self.table.get(id))
    

    def find(self, name: str) -> Optional[WordPack]:
        '''Finds a wordpack by its name.'''
        res = self.db.q(f"{self.qry_template} where {self.table.c.name} like ?", [name])
        return WordPack.from_cols(res[0]) if res else None
    

    def init_defaults(self):
        '''Seed the built-in word list and game decks.
        A pack the user has edited (it has an author) is left alone.'''
        data = files('meme_games.apps.word_packs').joinpath('data')
        for name, fname in (('Default', 'default.txt'), ('Prompts', 'prompts.txt'),
                             ('Topics', 'topics.txt'), (WRONGCHAT_PACK, 'wrongchat.txt')):
            words = data.joinpath(fname).read_text(encoding='utf-8')
            pack = self.find(name)
            if not pack:
                self.upsert(WordPack(name=name, words_=words))
            elif not pack.author_id and pack.words_ != words:
                pack.words_ = words
                self.upsert(pack)
