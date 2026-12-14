__all__ = ['User', 'UserManager', 'user_beforeware', 'DEFAULT_NAME']

import os
import time
from dataclasses import dataclass
import fastlite as fl
from ..core import *

DEFAULT_NAME = 'Guest'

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

    async def set_picture(self, file: UploadFile, content_path=None):
        """Sets the user's profile picture."""
        if content_path is None: content_path = os.environ.get('USER_CONTENT_DIR', './user-content')
        self.reset_picture(content_path)
        fname = f"{self.uid}_{time.time()}.{file.filename.split('.')[-1]}"
        dir = Path(content_path)
        dir.mkdir(parents=True, exist_ok=True)
        with open(dir/fname, 'wb') as f: f.write(await file.read())
        self.avatar = str(fname)

    def reset_picture(self, content_path=None):
        """Removes the user's profile picture."""
        if not self.avatar: return
        if content_path is None: content_path = os.environ.get('USER_CONTENT_DIR', './user-content')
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
