from starlette.routing import compile_path
from .imports import *

__all__ = ['random_id']


def random_id(size=5): return ''.join(random.choices(string.ascii_lowercase+string.digits, k=size))