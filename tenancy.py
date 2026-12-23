"""Request-scoped workspace state.

Single-user mode uses one default state. In account mode every access must run
inside an explicit tenant; a missing tenant raises instead of using a default.
"""
import base64, contextvars, os, re, threading
from collections import deque
from collections.abc import MutableMapping
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

CURRENT = contextvars.ContextVar('careerpilot_tenant', default=None)


class TenantRequired(RuntimeError):
    """Workspace state was requested without an authenticated account."""


class State:
    def __init__(self):
        self.write_lock = threading.Lock()
        self.scan_lock = threading.Lock()
        self.google_lock = threading.RLock()
        self.scan_cancel = threading.Event()
        self.scan_progress = {'running': False, 'completed': 0, 'total': 0}
        self.token = {}
        self.oauth_states = {}


class Tenant(State):
    def __init__(self, identifier, directory):
        super().__init__()
        self.id = identifier
        self.directory = directory
        self.db = directory / 'workspace.sqlite3'
        self.closed = False
        self.demo = False
        self.restore_attempted = False
        self.requests = deque()
        self.requests_lock = threading.Lock()


DEFAULT = State()
_tenants = {}
_tenants_lock = threading.Lock()


def accounts_dir():
    value = os.environ.get('CAREERPILOT_ACCOUNTS_DIR')
    return Path(value).expanduser().resolve() if value else None


def multi_user():
    return bool(os.environ.get('CAREERPILOT_ACCOUNTS_DIR'))


def public_origin():
    """The one HTTPS origin this server answers for, or None for loopback only."""
    value = os.environ.get('CAREERPILOT_PUBLIC_ORIGIN')
    if not value or not multi_user():
        return None
    value = value.strip().rstrip('/').lower()
    if not re.fullmatch(r'https://[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?(?::\d{1,5})?', value):
        raise RuntimeError('CAREERPILOT_PUBLIC_ORIGIN must look like https://example.org')
    return value.removesuffix(':443')


def public_host():
    origin = public_origin()
    return urlsplit(origin).netloc if origin else None


def tenant(identifier):
    """Return the one in-process state object for an account ID issued by the server."""
    if not re.fullmatch(r'[0-9a-f]{32}', identifier):
        raise ValueError('Invalid account ID')
    directory = accounts_dir() / 'tenants' / identifier
    with _tenants_lock:
        found = _tenants.get(directory)
        if found is None:
            found = _tenants[directory] = Tenant(identifier, directory)
        return found


def loaded():
    with _tenants_lock:
        return list(_tenants.values())


def current():
    found = CURRENT.get()
    if found is not None:
        if found.closed:
            raise TenantRequired('Account is closed')
        return found
    if multi_user():
        raise TenantRequired('No account in context')
    return DEFAULT


@contextmanager
def use(found):
    marker = CURRENT.set(found)
    try:
        yield found
    finally:
        CURRENT.reset(marker)


def db_path(default):
    found = current()
    return default if found is DEFAULT else found.db


def is_demo():
    return getattr(CURRENT.get(), 'demo', False)


def bound(function):
    """Carry the caller's tenant into one worker-thread call."""
    context = contextvars.copy_context()
    return lambda *args: context.copy().run(function, *args)


def master_key():
    raw = Path(os.environ['CAREERPILOT_MASTER_KEY_FILE']).read_bytes().strip()
    key = base64.urlsafe_b64decode(raw)
    if len(key) != 32:
        raise ValueError('Invalid master key')
    return key


def derive(purpose):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    kdf = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b'careerpilot-v1:' + purpose.encode())
    return base64.urlsafe_b64encode(kdf.derive(master_key()))


def tenant_key(purpose):
    """Per-account Fernet key, or None in single-user mode (callers use their key file)."""
    found = current()
    return None if found is DEFAULT else derive(purpose + ':' + found.id)


class StateDict(MutableMapping):
    def __init__(self, name): self._name = name
    def _target(self): return getattr(current(), self._name)
    def __getitem__(self, key): return self._target()[key]
    def __setitem__(self, key, value): self._target()[key] = value
    def __delitem__(self, key): del self._target()[key]
    def __iter__(self): return iter(self._target())
    def __len__(self): return len(self._target())


class StateLock:
    def __init__(self, name): self._name = name
    def _target(self): return getattr(current(), self._name)
    def acquire(self, *args, **kwargs): return self._target().acquire(*args, **kwargs)
    # Resolve through CURRENT directly: a closed account must still release its locks.
    def release(self): getattr(CURRENT.get() or DEFAULT, self._name).release()
    def locked(self): return self._target().locked()
    def __enter__(self): return self.acquire()
    def __exit__(self, *exc): self.release()


class StateEvent:
    def __init__(self, name): self._name = name
    def _target(self): return getattr(current(), self._name)
    def set(self): self._target().set()
    def clear(self): self._target().clear()
    def is_set(self): return self._target().is_set()
