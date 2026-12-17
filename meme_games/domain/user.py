__all__ = ['User', 'UserManager', 'user_beforeware', 'DEFAULT_NAME']

import time
from dataclasses import dataclass
import fastlite as fl
from ..core import *

DEFAULT_NAME = 'Guest'
_AVATAR_EXTS = {'.png', '.jpg', '.jpeg', '.gif', '.webp'}
_AVATAR_MAX = 5 * 1024 * 1024

@dataclass
class User(Model):
    uid: str
    name: str
    avatar: Optional[str] = None
    named: bool = False
    kind: str = 'human'

    @property
    def needs_name(self) -> bool:
        '''Rows written before the flag existed count as named if they carry a custom name.'''
        return not self.named and self.name == DEFAULT_NAME

    async def set_picture(self, file: UploadFile, content_path='./user-content'):
        """Sets the user's profile picture."""
        suffix = Path(file.filename or '').suffix.lower()
        if suffix not in _AVATAR_EXTS: raise HTTPException(400, 'Avatar must be a png, jpg, gif, or webp')
        data = await file.read(_AVATAR_MAX + 1)
        if len(data) > _AVATAR_MAX: raise HTTPException(400, 'Avatar must be 5 MB or smaller')
        self.reset_picture(content_path)
        fname = f'{self.uid}_{time.time()}{suffix}'
        directory = Path(content_path)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / fname).write_bytes(data)
        self.avatar = fname

    def reset_picture(self, content_path='./user-content'):
        """Removes the user's profile picture."""
        if not self.avatar: return
        path = Path(content_path)/self.avatar
        path.unlink(missing_ok=True)
        self.avatar = None
        
    def __eq__(self, value: 'User'): return self.uid == value.uid

class UserManager(DataRepository):
    """Manages user data and database operations."""
    def _set_tables(self): 
        self.db.create_table('user', User.columns(), pk='uid', transform=True)
        self.db.t.user.cls = User
        self.users: fl.Table = self.db.t.user
        return self.users
    
    def create(self, uid: str=None, name: str = DEFAULT_NAME, named=False, kind='human') -> User:
        u = User(uid or random_id(), name, named=named, kind=kind)
        self.users.insert(u)
        return u
    
    def get(self, uid: str) -> User: return self.users.get(uid)
    def update(self, user: User) -> User: return self.users.update(user)
    
    def get_or_create(self, sess: dict, name: str = DEFAULT_NAME) -> User:
        """Gets a user from the database or creates a new one based on the session."""
        sess = sess['session'] if 'session' in sess else sess
        uid = sess.setdefault('uid', random_id())
        if uid in self.users: return self.users[uid]
        return self.create(uid, name)

DI.register_service(UserManager)

def user_beforeware(manager: UserManager, skip=None):
    '''Makes sure that request always contains valid user'''
    def before(req: Request): req.state.user = manager.get_or_create(req.session)
    return Beforeware(before, skip)
