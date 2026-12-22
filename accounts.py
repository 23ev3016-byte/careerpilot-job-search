"""Opt-in invited accounts. Each account owns a separate database and derived keys.

Active only when CAREERPILOT_ACCOUNTS_DIR is set. Still loopback-only: this is the
account layer for a private beta, not permission to expose the server publicly.
"""
import hashlib, hmac, json, os, queue, re, secrets, shutil, sqlite3, threading, time
from contextlib import contextmanager
from datetime import datetime, timezone
from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
import tenancy
import workspace as w

COOKIE = 'careerpilot_session'
SESSION_SECONDS = 14 * 86400
IDLE_SECONDS = 3 * 86400
MAX_SESSIONS = 10
MAX_ACCOUNTS = int(os.environ.get('CAREERPILOT_MAX_ACCOUNTS', '25'))
INVITE_SECONDS = 7 * 86400
FAILURE_WINDOW = 900
MAX_FAILURES = 8
MAX_FAILURES_GLOBAL = 60
REQUESTS_PER_MINUTE = 300
MAX_DB_BYTES = 200 * 1024 * 1024
LOG_SECONDS = 90 * 86400
SCRYPT = (32768, 8, 3)
HASH_SLOTS = threading.BoundedSemaphore(2)  # each hash needs about 32 MiB
SIGN_IN = 'Email or password is incorrect'
PUBLIC = {'/login', '/api/health', '/api/auth/login', '/api/auth/register', '/api/auth/recover'}
PAGES = {'/', '/workspace', '/account', '/classic'}


# Storage ---------------------------------------------------------------------

@contextmanager
def store(write=False):
    root = tenancy.accounts_dir()
    if root is None:
        w.fail(404, 'Accounts are not enabled')
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    c = sqlite3.connect(root / 'accounts.sqlite3', timeout=15, isolation_level=None)
    c.row_factory = sqlite3.Row
    try:
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        yield c
        c.execute('COMMIT')
    except BaseException:
        if c.in_transaction:
            c.execute('ROLLBACK')
        raise
    finally:
        c.close()


def startup():
    """Create the schema and refuse to run with a missing or different master key."""
    marker = hashlib.sha256(tenancy.derive('key-check')).hexdigest()
    with store(True) as c:
        for statement in (
            'CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY,v TEXT NOT NULL)',
            """CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT NOT NULL UNIQUE,password TEXT NOT NULL,
               recovery TEXT NOT NULL,role TEXT NOT NULL,status TEXT NOT NULL,created REAL NOT NULL)""",
            """CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
               created REAL NOT NULL,seen REAL NOT NULL)""",
            'CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id)',
            """CREATE TABLE IF NOT EXISTS invites(code TEXT PRIMARY KEY,email TEXT NOT NULL,role TEXT NOT NULL,
               expires REAL NOT NULL)""",
            'CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY,k TEXT NOT NULL,at REAL NOT NULL)',
            'CREATE TABLE IF NOT EXISTS security_log(id INTEGER PRIMARY KEY,at REAL NOT NULL,user_id TEXT,event TEXT NOT NULL)',
        ):
            c.execute(statement)
        row = c.execute("SELECT v FROM meta WHERE k='key-check'").fetchone()
        if row is None:
            c.execute("INSERT INTO meta VALUES('key-check',?)", (marker,))
        elif not hmac.compare_digest(row['v'], marker):
            raise RuntimeError('Master key does not match this accounts directory')


def log(c, event, user_id=None):
    c.execute('DELETE FROM security_log WHERE at<?', (time.time() - LOG_SECONDS,))
    c.execute('INSERT INTO security_log(at,user_id,event) VALUES(?,?,?)', (time.time(), user_id, event))


# Credentials -----------------------------------------------------------------

def normal_email(value):
    email = value.strip().casefold()
    if len(email) > 254 or not re.fullmatch(r'[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+', email):
        w.fail(422, 'Enter a valid email address')
    return email


def scrypt(password, salt, n, r, p):
    with HASH_SLOTS:
        return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=32, maxmem=128 * 1024 * 1024)


def hash_password(password):
    salt = secrets.token_bytes(16)
    return json.dumps([*SCRYPT, salt.hex(), scrypt(password, salt, *SCRYPT).hex()])


def verify_password(password, stored):
    n, r, p, salt, expected = json.loads(stored)
    return hmac.compare_digest(scrypt(password, bytes.fromhex(salt), n, r, p).hex(), expected)


# Unknown accounts cost the same hash as real ones.
DUMMY = json.dumps([*SCRYPT, '00' * 16, '00' * 32])


def check_new_password(password, email):
    if not 12 <= len(password) <= 256:
        w.fail(422, 'Use a password of 12 to 256 characters')
    if password.casefold() == email or len(set(password)) < 5:
        w.fail(422, 'Choose a less predictable password')


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def new_code():
    raw = secrets.token_hex(16)
    return '-'.join(raw[i:i + 8] for i in range(0, 32, 8))


def begin_attempt(kind, email):
    """Record the attempt before checking it, so parallel guesses cannot pass the limit."""
    key, now = digest(kind + ':' + email), time.time()
    with store(True) as c:
        c.execute('DELETE FROM attempts WHERE at<?', (now - FAILURE_WINDOW,))
        mine = c.execute('SELECT COUNT(*) FROM attempts WHERE k=?', (key,)).fetchone()[0]
        everyone = c.execute('SELECT COUNT(*) FROM attempts WHERE at>?', (now - 60,)).fetchone()[0]
        blocked = mine >= MAX_FAILURES or everyone >= MAX_FAILURES_GLOBAL
        if not blocked:
            c.execute('INSERT INTO attempts(k,at) VALUES(?,?)', (key, now))
    if blocked:
        w.fail(429, 'Too many attempts. Try again in 15 minutes.')
    return key


# Sessions --------------------------------------------------------------------

def create_session(c, user_id):
    token, now = secrets.token_urlsafe(32), time.time()
    c.execute('DELETE FROM sessions WHERE created<? OR seen<?', (now - SESSION_SECONDS, now - IDLE_SECONDS))
    c.execute('INSERT INTO sessions VALUES(?,?,?,?)', (digest(token), user_id, now, now))
    c.execute("""DELETE FROM sessions WHERE user_id=? AND token NOT IN
                 (SELECT token FROM sessions WHERE user_id=? ORDER BY created DESC,rowid DESC LIMIT ?)""",
              (user_id, user_id, MAX_SESSIONS))
    return token


def session_user(token):
    if not token or len(token) > 128:
        return None
    now, key = time.time(), digest(token)
    with store() as c:
        row = c.execute("""SELECT u.id,u.email,u.role,u.created,s.seen FROM sessions s JOIN users u ON u.id=s.user_id
                           WHERE s.token=? AND u.status='active' AND s.created>=? AND s.seen>=?""",
                        (key, now - SESSION_SECONDS, now - IDLE_SECONDS)).fetchone()
    if row and now - row['seen'] > 300:
        with store(True) as c:
            c.execute('UPDATE sessions SET seen=? WHERE token=?', (now, key))
    return dict(row, session=key) if row else None


def set_cookie(response, token):
    # Lax, not Strict: Google returns to the callback through a cross-site navigation.
    # Secure is omitted because this mode only accepts plain-HTTP loopback hosts.
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite='lax', path='/')
    return response


def over_rate(tenant):
    now = time.monotonic()
    with tenant.requests_lock:
        while tenant.requests and now - tenant.requests[0] > 60:
            tenant.requests.popleft()
        if len(tenant.requests) >= REQUESTS_PER_MINUTE:
            return True
        tenant.requests.append(now)
        return False


def over_quota(tenant):
    try:
        return tenant.db.stat().st_size > MAX_DB_BYTES
    except OSError:
        return False


def refuse(code, message, **headers):
    return JSONResponse({'detail': message}, code, headers={'Cache-Control': 'no-store', **headers})


async def guard(request, call_next):
    """Authenticate, then run the request inside exactly one account's context."""
    path = request.url.path
    unsafe = request.method not in ('GET', 'HEAD', 'OPTIONS')
    if unsafe:
        origin = request.headers.get('origin')
        if request.headers.get('x-careerpilot') != 'local' or (origin and origin != str(request.base_url).rstrip('/')):
            return refuse(403, 'Same-origin request required')
    if path.startswith('/static/') or path in PUBLIC:
        return await call_next(request)
    user = await run_in_threadpool(session_user, request.cookies.get(COOKIE))
    if user is None:
        if request.method == 'GET' and path in PAGES:
            return RedirectResponse('/login', 303, headers={'Cache-Control': 'no-store'})
        return refuse(401, 'Sign in required', **{'X-CareerPilot-Login': '1'})
    if path == '/classic':  # keeps its tracker in shared browser storage
        return RedirectResponse('/workspace', 303)
    # A tab opened by one account must not write into the account signed in later.
    page_account = request.headers.get('x-careerpilot-account')
    if page_account and page_account != user['id']:
        return refuse(409, 'A different account is now signed in. Reload this page.')
    tenant = tenancy.tenant(user['id'])
    if over_rate(tenant):
        return refuse(429, 'Too many requests. Retry in one minute.', **{'Retry-After': '60'})
    if unsafe and request.method != 'DELETE' and path not in ('/api/workspace/clear', '/api/auth/logout', '/api/account/delete') \
            and over_quota(tenant):
        return refuse(507, 'Workspace storage limit reached. Export and clear old data.')
    request.state.user = user
    with tenancy.use(tenant):
        response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    return response


# Routes ----------------------------------------------------------------------

class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class Register(Login):
    invite: str = Field(max_length=100)


class Recover(BaseModel):
    email: str = Field(max_length=254)
    recovery: str = Field(max_length=100)
    password: str = Field(max_length=256)


class ChangePassword(BaseModel):
    current: str = Field(max_length=256)
    password: str = Field(max_length=256)


class Delete(BaseModel):
    password: str = Field(max_length=256)
    confirm: bool = False


class NewInvite(BaseModel):
    email: str = Field(max_length=254)


class Status(BaseModel):
    active: bool


def page(name):
    if not tenancy.multi_user():
        w.fail(404, 'Accounts are not enabled')
    return FileResponse(w.ROOT / 'static' / name, headers={'Cache-Control': 'no-store'})


def signed_in(request):
    user = getattr(request.state, 'user', None)
    if user is None:
        w.fail(404, 'Accounts are not enabled')
    return user


def admin(request):
    user = signed_in(request)
    if user['role'] != 'admin':
        w.fail(403, 'Administrator access required')
    return user


@w.app.get('/login')
def login_page(): return page('login.html')


@w.app.get('/account')
def account_page(): return page('account.html')


def issue_invite(email, role='user'):
    email, code = normal_email(email), new_code()
    with store(True) as c:
        c.execute('DELETE FROM invites WHERE email=? OR expires<?', (email, time.time()))
        if c.execute('SELECT 1 FROM users WHERE email=?', (email,)).fetchone():
            w.fail(409, 'An account already uses this email')
        c.execute('INSERT INTO invites VALUES(?,?,?,?)', (digest(code), email, role, time.time() + INVITE_SECONDS))
        log(c, 'invite.created')
    return code


@w.app.post('/api/auth/register')
def register(x: Register):
    email = normal_email(x.email)
    key = begin_attempt('register', email)
    code = digest(x.invite.strip().lower())
    find = 'SELECT role FROM invites WHERE code=? AND email=? AND expires>?'
    with store() as c:
        if not c.execute(find, (code, email, time.time())).fetchone():
            w.fail(403, 'Invitation is invalid, expired or issued for another email')
    check_new_password(x.password, email)
    password, recovery, user_id = hash_password(x.password), new_code(), secrets.token_hex(16)
    with store(True) as c:
        invite = c.execute(find, (code, email, time.time())).fetchone()
        if not invite:
            w.fail(403, 'Invitation is invalid, expired or issued for another email')
        if c.execute('SELECT COUNT(*) FROM users').fetchone()[0] >= MAX_ACCOUNTS:
            w.fail(409, 'This beta has reached its account limit')
        c.execute('DELETE FROM invites WHERE code=?', (code,))
        c.execute('INSERT INTO users VALUES(?,?,?,?,?,?,?)',
                  (user_id, email, password, digest(recovery), invite['role'], 'active', time.time()))
        c.execute('DELETE FROM attempts WHERE k=?', (key,))
        log(c, 'account.created', user_id)
        token = create_session(c, user_id)
    return set_cookie(JSONResponse({'ok': True, 'recovery_code': recovery}, headers={'Cache-Control': 'no-store'}), token)


@w.app.post('/api/auth/login')
def login(x: Login):
    email = normal_email(x.email)
    key = begin_attempt('login', email)
    with store() as c:
        user = c.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
    valid = verify_password(x.password, user['password'] if user else DUMMY)
    if not valid or not user or user['status'] != 'active':
        with store(True) as c:
            log(c, 'login.failed', user['id'] if user else None)
        w.fail(401, SIGN_IN)
    with store(True) as c:
        # Recheck: the password or status may have changed while hashing.
        if not c.execute("SELECT 1 FROM users WHERE id=? AND password=? AND status='active'",
                         (user['id'], user['password'])).fetchone():
            w.fail(401, SIGN_IN)
        c.execute('DELETE FROM attempts WHERE k=?', (key,))
        token = create_session(c, user['id'])
        log(c, 'login', user['id'])
    return set_cookie(JSONResponse({'ok': True}, headers={'Cache-Control': 'no-store'}), token)


@w.app.post('/api/auth/recover')
def recover(x: Recover):
    email = normal_email(x.email)
    key = begin_attempt('recover', email)
    check_new_password(x.password, email)
    supplied, password, recovery = digest(x.recovery.strip().lower()), hash_password(x.password), new_code()
    with store(True) as c:
        user = c.execute("SELECT * FROM users WHERE email=? AND status='active'", (email,)).fetchone()
        valid = bool(user) and hmac.compare_digest(user['recovery'], supplied)
        if valid:
            c.execute('UPDATE users SET password=?,recovery=? WHERE id=?', (password, digest(recovery), user['id']))
            c.execute('DELETE FROM sessions WHERE user_id=?', (user['id'],))
            c.execute('DELETE FROM attempts WHERE k IN (?,?)', (key, digest('login:' + email)))
        log(c, 'recovery.used' if valid else 'recovery.failed', user['id'] if user else None)
    if not valid:
        w.fail(401, 'Email or recovery code is incorrect')
    return {'ok': True, 'recovery_code': recovery}


@w.app.post('/api/auth/logout')
def logout(request: Request):
    user = signed_in(request)
    with store(True) as c:
        c.execute('DELETE FROM sessions WHERE token=?', (user['session'],))
        log(c, 'logout', user['id'])
    response = JSONResponse({'ok': True})
    response.delete_cookie(COOKIE, path='/', httponly=True, samesite='lax')
    return response


@w.app.get('/api/account')
def account(request: Request):
    user = signed_in(request)
    with store() as c:
        sessions = [{'created': r['created'], 'seen': r['seen'], 'current': r['token'] == user['session']}
                    for r in c.execute('SELECT * FROM sessions WHERE user_id=? ORDER BY seen DESC', (user['id'],))]
        events = [dict(r) for r in c.execute(
            'SELECT at,event FROM security_log WHERE user_id=? ORDER BY id DESC LIMIT 20', (user['id'],))]
    return {'id': user['id'], 'email': user['email'], 'role': user['role'], 'created': user['created'],
            'email_verified': False, 'sessions': sessions, 'events': events}


@w.app.post('/api/account/sessions/revoke-others')
def revoke_others(request: Request):
    user = signed_in(request)
    with store(True) as c:
        count = c.execute('DELETE FROM sessions WHERE user_id=? AND token<>?', (user['id'], user['session'])).rowcount
        log(c, 'sessions.revoked', user['id'])
    return {'revoked': count}


def confirm_password(user, password):
    key = begin_attempt('confirm', user['email'])
    with store() as c:
        stored = c.execute('SELECT password FROM users WHERE id=?', (user['id'],)).fetchone()['password']
    if not verify_password(password, stored):
        w.fail(403, 'Current password is incorrect')
    with store(True) as c:
        c.execute('DELETE FROM attempts WHERE k=?', (key,))


@w.app.post('/api/account/password')
def change_password(x: ChangePassword, request: Request):
    user = signed_in(request)
    confirm_password(user, x.current)
    check_new_password(x.password, user['email'])
    password = hash_password(x.password)
    with store(True) as c:
        c.execute('UPDATE users SET password=? WHERE id=?', (password, user['id']))
        c.execute('DELETE FROM sessions WHERE user_id=? AND token<>?', (user['id'], user['session']))
        log(c, 'password.changed', user['id'])
    return {'ok': True}


@w.app.get('/api/account/export')
def export(request: Request):
    """Everything stored for this account except credentials, tokens and hashes."""
    from cryptography.fernet import Fernet, InvalidToken
    user = signed_in(request)
    crypt = Fernet(tenancy.tenant_key('library'))
    tables = {}
    with w.db() as c:
        names = [r['name'] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        for name in names:
            rows = [dict(r) for r in c.execute(f'SELECT * FROM "{name}"')]
            for row in rows:
                if name == 'private_library':
                    try:
                        row['payload'] = json.loads(crypt.decrypt(row['payload']))
                    except InvalidToken:
                        row['payload'] = None
                elif name in ('settings', 'jobs'):
                    column = 'v' if name == 'settings' else 'data'
                    row[column] = json.loads(row[column])
            tables[name] = rows
    body = json.dumps({'exported_at': datetime.now(timezone.utc).isoformat(),
                       'account': {k: user[k] for k in ('email', 'role', 'created')}, 'workspace': tables},
                      ensure_ascii=False, indent=1)
    with store(True) as c:
        log(c, 'account.exported', user['id'])
    return Response(body, media_type='application/json',
                    headers={'Content-Disposition': 'attachment; filename="careerpilot-account.json"'})


def stop_activity(tenant):
    """Cancel work and drop in-memory Google access for a disabled or deleted account."""
    tenant.scan_cancel.set()
    with tenant.google_lock:
        tenant.token.clear()
        tenant.oauth_states.clear()


def erase(user_id):
    """Remove one closed account's files, then its row. Safe to retry after a failure."""
    tenant = tenancy.tenant(user_id)
    tenant.closed = True
    stop_activity(tenant)
    if not tenant.scan_lock.acquire(timeout=5):
        return False
    try:
        for _ in range(10):
            try:
                if tenant.directory.exists():
                    shutil.rmtree(tenant.directory)
                break
            except OSError:  # Windows keeps briefly open database files locked
                time.sleep(.2)
        else:
            return False
        with store(True) as c:
            c.execute("DELETE FROM users WHERE id=? AND status='deleting'", (user_id,))
            c.execute('UPDATE security_log SET user_id=NULL WHERE user_id=?', (user_id,))
            log(c, 'account.deleted')
        return True
    finally:
        tenant.scan_lock.release()


@w.app.post('/api/account/delete')
def delete_account(x: Delete, request: Request):
    user = signed_in(request)
    if not x.confirm:
        w.fail(422, 'Confirm permanent account deletion')
    confirm_password(user, x.password)
    google = w.google_disconnect()
    with store(True) as c:
        c.execute("UPDATE users SET status='deleting' WHERE id=?", (user['id'],))
        c.execute('DELETE FROM sessions WHERE user_id=?', (user['id'],))
    complete = erase(user['id'])
    response = JSONResponse({'ok': True, 'complete': complete, 'google_revoked': google['revoked']})
    response.delete_cookie(COOKIE, path='/', httponly=True, samesite='lax')
    return response


@w.app.get('/api/admin/users')
def list_users(request: Request):
    """Account administration only; never exposes workspace content."""
    admin(request)
    with store() as c:
        return {'limit': MAX_ACCOUNTS, 'users': [dict(r) for r in c.execute(
            """SELECT u.id,u.email,u.role,u.status,u.created,MAX(s.seen) AS seen FROM users u
               LEFT JOIN sessions s ON s.user_id=u.id GROUP BY u.id ORDER BY u.created""")]}


@w.app.post('/api/admin/invites')
def create_invite(x: NewInvite, request: Request):
    admin(request)
    return {'code': issue_invite(x.email), 'expires_in_days': INVITE_SECONDS // 86400}


@w.app.post('/api/admin/users/{user_id}/status')
def set_status(user_id: str, x: Status, request: Request):
    admin(request)
    with store(True) as c:
        row = c.execute('SELECT role,status FROM users WHERE id=?', (user_id,)).fetchone()
        if not row or row['status'] == 'deleting':
            w.fail(404, 'Unknown account')
        if row['role'] == 'admin':
            w.fail(409, 'Administrator accounts are managed from the command line')
        c.execute('UPDATE users SET status=? WHERE id=?', ('active' if x.active else 'disabled', user_id))
        if not x.active:
            c.execute('DELETE FROM sessions WHERE user_id=?', (user_id,))
        log(c, 'account.enabled' if x.active else 'account.disabled', user_id)
    if not x.active:
        stop_activity(tenancy.tenant(user_id))
    return {'ok': True}


# Background work -------------------------------------------------------------

def tick(user_id):
    """One account's scheduled work. A failure here never reaches another account."""
    with store() as c:
        if not c.execute("SELECT 1 FROM users WHERE id=? AND status='active'", (user_id,)).fetchone():
            return
    tenant = tenancy.tenant(user_id)
    with tenancy.use(tenant):
        if not tenant.restore_attempted:
            tenant.restore_attempted = True
            w.auto_restore()
        try:
            w.scheduled_tick()
        except Exception as exc:
            with w.db() as c:
                w.audit(c, 'worker.error', type(exc).__name__)


def worker_loop(stop, interval=60, threads=2):
    """Bounded daemon workers; an account is queued once until its previous tick ends."""
    jobs, busy, lock = queue.Queue(), set(), threading.Lock()

    def consume():
        while True:
            user_id = jobs.get()
            if user_id is None:
                return
            try:
                if not stop.is_set():
                    tick(user_id)
            except Exception:
                pass  # account closed or its database unavailable; retried next round
            finally:
                with lock:
                    busy.discard(user_id)

    for number in range(threads):
        threading.Thread(target=consume, name=f'careerpilot-account-worker-{number}', daemon=True).start()
    while not stop.wait(interval):
        try:
            with store() as c:
                rows = c.execute("SELECT id,status FROM users WHERE status IN ('active','deleting')").fetchall()
            for row in rows:
                if row['status'] == 'deleting':
                    erase(row['id'])
                    continue
                with lock:
                    if row['id'] in busy:
                        continue
                    busy.add(row['id'])
                jobs.put(row['id'])
        except Exception:
            continue  # accounts database briefly unavailable
    for tenant in tenancy.loaded():
        tenant.scan_cancel.set()
    for _ in range(threads):
        jobs.put(None)
