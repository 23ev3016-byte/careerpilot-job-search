"""HTTPS origin, email verification, encrypted backup and the public demo. No real email."""
import base64, datetime, json, re, secrets, smtplib, socket, subprocess, sys, time
import pytest
import requests
from fastapi.testclient import TestClient
import accounts, demo, mailer, tenancy
import workspace as w
from scripts import accounts_backup
from tests.test_accounts import H, PASSWORD, fill, join, mode, routes  # noqa: F401 (mode is an autouse fixture)

ORIGIN = 'https://jobs.example.org'


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    class Server:
        def __init__(self, host, port, timeout): self.secure = False
        def __enter__(self): return self
        def __exit__(self, *exc): pass
        def starttls(self, context): self.secure = context.check_hostname
        def login(self, user, password): assert self.secure and password == 'fixture'
        def send_message(self, message):
            assert self.secure
            sent.append(message)
    monkeypatch.setattr(smtplib, 'SMTP', Server)
    for key, value in dict(HOST='smtp.example.org', FROM='beta@example.org', USER='beta', PASSWORD='fixture').items():
        monkeypatch.setenv('CAREERPILOT_SMTP_' + key, value)
    return sent


@pytest.fixture
def demo_mode(monkeypatch):
    monkeypatch.setenv('CAREERPILOT_DEMO', '1')
    demo._created.clear()


def visitor():
    client = TestClient(w.app, headers=H)
    assert client.post('/api/auth/demo').status_code == 200
    return client


# HTTPS -----------------------------------------------------------------------

def test_public_origin_controls_host_cookie_and_redirect(monkeypatch):
    monkeypatch.setenv('CAREERPILOT_PUBLIC_ORIGIN', ORIGIN)
    client = TestClient(w.app, headers=H, base_url=ORIGIN, follow_redirects=False)
    r = client.post('/api/auth/register', headers={'Origin': ORIGIN}, json={'email': 'a@example.com', 'invite': accounts.issue_invite('a@example.com'), 'password': PASSWORD})
    cookie = r.headers['set-cookie']
    assert cookie.startswith('__Host-') and 'Secure' in cookie and 'Domain' not in cookie
    page = client.get('/workspace')
    assert page.status_code == 200 and 'max-age' in page.headers['strict-transport-security']
    # The proxy talks plain HTTP to the server but the browser origin is HTTPS.
    assert client.put('/api/workspace/profile', json={'name': 'x'}, headers={'Origin': 'http://jobs.example.org'}).status_code == 403
    for host in ('127.0.0.1', 'localhost', 'evil.example', 'jobs.example.org.evil.example'):
        assert client.get('/login', headers={'Host': host}).status_code == 421
        assert client.get('/api/health', headers={'Host': host}).status_code == 200
    r = client.get('/login?x=1', headers={'X-Forwarded-Proto': 'http'})
    assert r.status_code == 308 and r.headers['location'] == ORIGIN + '/login'


@pytest.mark.parametrize('value', ['http://jobs.example.org', 'https://a.example/path', 'https://user@a.example', 'https://*.example', 'jobs.example.org'])
def test_unsafe_origins_are_refused(monkeypatch, value):
    monkeypatch.setenv('CAREERPILOT_PUBLIC_ORIGIN', value)
    with pytest.raises(RuntimeError):
        tenancy.public_origin()


def test_origin_never_opens_single_user_mode(monkeypatch):
    monkeypatch.delenv('CAREERPILOT_ACCOUNTS_DIR')
    monkeypatch.setenv('CAREERPILOT_PUBLIC_ORIGIN', ORIGIN)
    assert TestClient(w.app, base_url=ORIGIN).get('/api/workspace').status_code == 403


def test_request_size_limits():
    alice = join('alice@example.com')
    assert alice.post('/api/resume', content=b'x' * (accounts.MAX_BODY + 1)).status_code == 413
    assert alice.post('/api/resume', content=iter([b'x'])).status_code == 411


def test_real_tls_server(tmp_path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'localhost')])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1)
            .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName('localhost')]), False)
            .add_extension(x509.BasicConstraints(True, None), True).sign(key, hashes.SHA256()))
    (tmp_path / 'c.pem').write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (tmp_path / 'k.pem').write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
    base, command = f'https://localhost:{port}', [sys.executable, 'scripts/accounts_admin.py', '--root', str(tenancy.accounts_dir()), '--key', str(tmp_path / 'keys' / 'master.key'), 'run', '--port', str(port)]
    assert subprocess.run([*command, '--host', '0.0.0.0'], cwd=w.ROOT, capture_output=True).returncode == 1
    process = subprocess.Popen([*command, '--origin', base, '--cert', str(tmp_path / 'c.pem'), '--cert-key', str(tmp_path / 'k.pem')], cwd=w.ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        session = requests.Session(); session.verify = str(tmp_path / 'c.pem'); session.trust_env = False
        for _ in range(80):
            try:
                session.get(base + '/api/health', timeout=2); break
            except requests.ConnectionError: time.sleep(.25)
        body = {'email': 'a@example.com', 'invite': accounts.issue_invite('a@example.com'), 'password': PASSWORD}
        r = session.post(base + '/api/auth/register', json=body, headers={**H, 'Origin': base}, timeout=15)
        assert r.status_code == 200, r.text
        assert session.get(base + '/api/workspace', timeout=10).status_code == 200
    finally:
        # The launcher starts uvicorn as a child; stop both.
        if sys.platform == 'win32':
            subprocess.run(['taskkill', '/F', '/T', '/PID', str(process.pid)], capture_output=True)
        else:
            subprocess.run(['pkill', '-P', str(process.pid)]); process.terminate()
        process.wait(10)


# Email -----------------------------------------------------------------------

def test_verification_is_required_and_code_is_single_use(outbox):
    alice, bob = join('alice@example.com'), join('bob@example.com')
    plain = TestClient(w.app, headers=H, cookies=alice.cookies, follow_redirects=False)
    assert plain.get('/workspace').headers['location'] == '/account'
    for method, path in routes():
        if path not in accounts.PAGES | accounts.PUBLIC and not path.startswith(('/api/account', '/api/auth/')):
            assert alice.request(method, path).status_code == 403, path
    assert alice.post('/api/account/verification').status_code == 200
    assert alice.post('/api/account/verification').status_code == 429
    assert outbox[0]['To'] == 'alice@example.com' and len(outbox) == 1
    code = re.search(r'\b\d{8}\b', outbox[0].get_content()).group(0)
    assert code.encode() not in (tenancy.accounts_dir() / 'accounts.sqlite3').read_bytes()
    confirm = '/api/account/verification/confirm'
    assert bob.post(confirm, json={'code': code}).status_code == 403  # bound to one account
    assert alice.post(confirm, json={'code': '00000000' if code != '00000000' else '1'}).status_code == 403
    assert alice.post(confirm, json={'code': code}).status_code == 200
    assert alice.get('/api/workspace').status_code == 200 and alice.get('/api/account').json()['email_verified'] is True
    assert bob.get('/api/workspace').status_code == 403


def test_codes_expire_and_guesses_are_limited(outbox):
    alice = join('alice@example.com')
    alice.post('/api/account/verification')
    code = re.search(r'\b\d{8}\b', outbox[0].get_content()).group(0)
    with accounts.store(True) as c:
        c.execute('UPDATE verifications SET created=created-?', (accounts.CODE_SECONDS + 1,))
    url = '/api/account/verification/confirm'
    assert alice.post(url, json={'code': code}).status_code == 403
    assert [alice.post(url, json={'code': 'wrong'}).status_code for _ in range(accounts.MAX_FAILURES)][-1] == 429


def test_mail_failure_is_reported_without_details(outbox, monkeypatch):
    alice = join('alice@example.com')
    def broken(*args): raise smtplib.SMTPAuthenticationError(535, b'secret detail')
    monkeypatch.setattr(mailer, 'send', broken)
    r = alice.post('/api/account/verification')
    assert r.status_code == 502 and 'secret' not in r.text


def test_existing_accounts_database_gains_verification(tmp_path):
    alice = join('alice@example.com')
    with accounts.store(True) as c:
        c.execute('ALTER TABLE users DROP COLUMN verified'); c.execute('DROP TABLE verifications')
    accounts.startup()
    assert alice.get('/api/account').json()['email_verified'] is False and alice.get('/api/workspace').status_code == 200


# Backup ----------------------------------------------------------------------

def test_backup_round_trip_and_refusals(tmp_path, monkeypatch):
    import vault
    alice, bob = join('alice@example.com'), join('bob@example.com')
    fill(alice, 'ALICE-CANARY'); bob.get('/api/workspace')
    with tenancy.use(tenancy.tenant(alice.account)):
        vault.store_token(w.db_path(), 'client', 'a@gmail.test', 'refresh-secret')
    file, count = accounts_backup.create(tmp_path / 'backups')
    data = file.read_bytes()
    assert count == 2 and b'ALICE-CANARY' not in data and b'SQLite' not in data and b'alice@' not in data
    assert [p.name for p in file.parent.iterdir()] == [file.name] and not list(tenancy.accounts_dir().glob('.backup-*'))
    with pytest.raises(ValueError, match='not empty'):
        accounts_backup.restore(file)
    with pytest.raises(ValueError, match='outside'):
        accounts_backup.create(tenancy.accounts_dir() / 'inside')
    monkeypatch.setenv('CAREERPILOT_ACCOUNTS_DIR', str(tmp_path / 'restored'))
    for name, bad in (('cut', data[:-20]), ('flip', data[:200] + bytes([data[200] ^ 1]) + data[201:]), ('other', b'x' * 99)):
        (tmp_path / name).write_bytes(bad)
        with pytest.raises(ValueError):
            accounts_backup.restore(tmp_path / name)
        assert not (tmp_path / 'restored').exists()
    assert accounts_backup.restore(file) == 2
    accounts.startup()
    assert alice.get('/api/workspace').status_code == 401  # old sessions are gone
    assert alice.post('/api/auth/login', json={'email': 'alice@example.com', 'password': PASSWORD}).status_code == 200
    assert alice.get('/api/workspace').json()['applications'][0]['notes'] == 'ALICE-CANARY'
    assert alice.get('/api/workspace/answer-memory').json()['answers'] == {'experience': 'ALICE-CANARY'}
    with tenancy.use(tenancy.tenant(alice.account)):
        assert vault.load_token(w.db_path())['refresh_token'] == 'refresh-secret'


def test_backup_needs_the_same_key_and_chunks_in_order(tmp_path, monkeypatch):
    join('alice@example.com')
    monkeypatch.setattr(accounts_backup, 'CHUNK', 100)
    file, _ = accounts_backup.create(tmp_path / 'b')
    raw, start = file.read_bytes(), len(accounts_backup.MAGIC) + 23
    size = 4 + 116
    assert len(raw) > start + 3 * size
    swapped = raw[:start] + raw[start + size:start + 2 * size] + raw[start:start + size] + raw[start + 2 * size:]
    whole_chunks_only = raw[:start + 2 * size]
    monkeypatch.setenv('CAREERPILOT_ACCOUNTS_DIR', str(tmp_path / 'new'))
    for bad in (swapped, whole_chunks_only):
        (tmp_path / 'bad').write_bytes(bad)
        with pytest.raises(ValueError):
            accounts_backup.restore(tmp_path / 'bad')
    (tmp_path / 'other.key').write_bytes(base64.urlsafe_b64encode(secrets.token_bytes(32)))
    monkeypatch.setenv('CAREERPILOT_MASTER_KEY_FILE', str(tmp_path / 'other.key'))
    with pytest.raises(ValueError, match='different master key'):
        accounts_backup.restore(file)


def test_retention_only_removes_backups(tmp_path):
    join('alice@example.com')
    folder = tmp_path / 'b'; folder.mkdir()
    for name in ('notes.txt', 'careerpilot-mine.cpbackup'):
        (folder / name).write_text('keep')
    made = [accounts_backup.create(folder, 2)[0] for _ in range(3)]
    left = {p.name for p in folder.iterdir()}
    assert {'notes.txt', 'careerpilot-mine.cpbackup', made[-1].name} <= left and len(left) == 4


# Demo ------------------------------------------------------------------------

def test_demo_visitors_get_separate_sample_workspaces(demo_mode):
    one, two = visitor(), visitor()
    data = one.get('/api/workspace').json()
    assert data['demo'] is True and len(data['jobs']) >= 7 and all(j['source'] == 'sample' for j in data['jobs'])
    assert any('Payment language' in f for j in data['jobs'] for f in j['review_flags'])
    assert {a['status'] for a in data['applications']} == {'Interview', 'Applied', 'Ready for review', 'Saved'}
    job = data['applications'][0]['job_id']
    assert one.post('/api/workspace/application', json={'job_id': job, 'status': 'Withdrawn', 'notes': 'visitor one'}).status_code == 200
    assert 'visitor one' not in two.get('/api/workspace').text


def test_demo_blocks_accounts_google_and_large_scans(demo_mode):
    client = visitor()
    for method, path in routes():
        if path.startswith(demo.BLOCKED):
            assert client.request(method, path).status_code == 403, path
    for name in ('login', 'register', 'recover'):
        body = {'email': 'a@example.com', 'password': PASSWORD, 'invite': 'x', 'recovery': 'x'}
        assert client.post('/api/auth/' + name, json=body).status_code == 404
    draft = client.get('/api/workspace').json()['outreach'][0]
    assert client.post(f"/api/workspace/outreach/{draft['id']}/send", json={'confirm': True, 'revision': draft['revision']}).status_code == 409
    assert client.put('/api/workspace/profile', json={'boards': ['greenhouse:stripe']}).status_code == 422
    assert client.put('/api/workspace/profile', json={'boards': ['lever:fampay'], 'scheduled': True}).status_code == 200
    assert client.get('/api/workspace').json()['profile']['scheduled'] is False


def test_demo_capacity_expiry_and_exit(demo_mode, monkeypatch):
    import threading
    monkeypatch.setattr(demo, 'MAX_WORKSPACES', 1)
    first = visitor()
    assert TestClient(w.app, headers=H).post('/api/auth/demo').status_code == 503
    with accounts.store(True) as c:
        c.execute('UPDATE sessions SET seen=seen-?', (demo.IDLE + 1,))
    second = visitor()
    assert first.get('/api/workspace').status_code == 401
    with accounts.store(True) as c:
        c.execute('UPDATE users SET created=created-?', (demo.LIFETIME + 1,))
    stop = threading.Event()
    thread = threading.Thread(target=accounts.worker_loop, args=(stop, .05)); thread.start()
    folders = tenancy.accounts_dir() / 'tenants'
    for _ in range(100):
        if not any(folders.iterdir()): break
        time.sleep(.05)
    stop.set(); thread.join(10)
    assert not any(folders.iterdir()) and second.get('/api/workspace').status_code == 401


def test_demo_is_off_by_default():
    assert TestClient(w.app, headers=H).post('/api/auth/demo').status_code == 404
