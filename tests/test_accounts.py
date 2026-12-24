"""Account lifecycle and cross-account isolation. No live providers."""
import base64, json, re, secrets, sqlite3, threading, time
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
import tenancy
import workspace as w
import accounts
from scripts import accounts_admin

H = {'X-CareerPilot': 'local'}
PASSWORD = 'correct horse battery'


@pytest.fixture(autouse=True)
def mode(tmp_path, monkeypatch):
    key = tmp_path / 'keys' / 'master.key'
    key.parent.mkdir()
    key.write_bytes(base64.urlsafe_b64encode(secrets.token_bytes(32)))
    monkeypatch.setenv('CAREERPILOT_ACCOUNTS_DIR', str(tmp_path / 'accounts'))
    monkeypatch.setenv('CAREERPILOT_MASTER_KEY_FILE', str(key))
    monkeypatch.setattr(accounts, 'SCRYPT', (1024, 8, 1))
    monkeypatch.setattr(accounts, 'DUMMY', json.dumps([1024, 8, 1, '00' * 16, '00' * 32]))
    monkeypatch.setattr(w, 'DB', tmp_path / 'must-not-be-used.sqlite3')
    accounts.startup()
    yield
    assert not (tmp_path / 'must-not-be-used.sqlite3').exists()


def join(email, role='user'):
    client = TestClient(w.app, headers=H)
    r = client.post('/api/auth/register', json={'email': email, 'invite': accounts.issue_invite(email, role), 'password': PASSWORD})
    assert r.status_code == 200, r.text
    client.recovery = r.json()['recovery_code']
    client.account = client.get('/api/account').json()['id']
    return client


def fill(client, canary):
    """Put a recognisable private value in every kind of record."""
    assert client.put('/api/workspace/profile', json={'name': canary, 'skills': ['Python'], 'evidence': canary}).status_code == 200
    with tenancy.use(tenancy.tenant(client.account)), w.db() as c:
        c.execute('INSERT INTO jobs VALUES(?,?,?,1)', ('shared-job', json.dumps({'id': 'shared-job', 'title': 'Engineer', 'company': 'acme', 'location': 'India', 'source': 'none', 'description': canary, 'url': 'https://example.com/j', 'score': 80, 'matched': ['Python'], 'missing': []}), w.now()))
        w.put(c, 'latest_job_ids', ['shared-job'])
        c.execute("INSERT INTO contacts VALUES('hr@acme.example',?,'acme','https://acme.example',0)", (canary,))
        c.execute("INSERT INTO outreach(id,email,job_id,subject,body,kind,status,created) VALUES('shared-draft','hr@acme.example','shared-job',?,?,'introduction','draft',?)", (canary, canary, w.now()))
        c.execute("INSERT INTO interviews VALUES('shared-interview',?,'2030-01-01T00:00:00+00:00','2030-01-01T01:00:00+00:00','created',NULL,NULL)", (canary,))
        w.audit(c, 'fixture', canary)
    assert client.post('/api/workspace/application', json={'job_id': 'shared-job', 'status': 'Saved', 'notes': canary}).status_code == 200
    r = client.post('/api/workspace/private-library/resume', data={'label': canary, 'confirm': 'true', 'days': '7'}, files={'resume': ('cv.txt', canary.encode(), 'text/plain')})
    assert r.status_code == 200, r.text
    assert client.put('/api/workspace/answer-memory', json={'answers': {'experience': canary}, 'confirm': True}).status_code == 200
    return r.json()['id']


def routes():
    for route in w.app.routes:
        for method in getattr(route, 'methods', None) or ():
            if method != 'HEAD':
                yield method, re.sub(r'\{[^}]+\}', 'shared-draft', route.path)


def test_every_route_requires_a_session():
    client = TestClient(w.app, headers=H, follow_redirects=False)
    seen = 0
    for method, path in routes():
        if path in accounts.PUBLIC:
            continue
        r = client.request(method, path)
        assert (r.status_code == 303 and r.headers['location'] == '/login') if path in accounts.PAGES else r.status_code == 401, (method, path, r.status_code)
        seen += 1
    assert seen > 60


def test_reads_never_return_another_accounts_data(monkeypatch):
    import requests
    def offline(*args, **kwargs): raise requests.ConnectionError('offline test')
    monkeypatch.setattr(requests, 'get', offline)
    monkeypatch.setattr(requests, 'request', offline)
    alice, bob = join('alice@example.com'), join('bob@example.com')
    record = fill(alice, 'ALICE-CANARY')
    own = {}
    for method, path in routes():
        if method != 'GET' or path == '/classic':
            continue
        params = {'job_id': 'shared-job', 'outreach_id': 'shared-draft'}
        own[path] = 'ALICE-CANARY' in alice.get(path, params=params).text
        assert 'ALICE-CANARY' not in bob.get(path, params=params).text, path
    assert own['/api/workspace'] and own['/api/account/export'] and own['/api/workspace/application-page']
    url = '/api/workspace/private-library/' + record
    assert alice.get(url + '/download').text == 'ALICE-CANARY'
    assert bob.get(url + '/download').status_code == 404


def test_writes_only_change_the_callers_records():
    alice, bob = join('alice@example.com'), join('bob@example.com')
    record = fill(alice, 'ALICE-CANARY')
    before = alice.get('/api/workspace').json()
    assert bob.delete('/api/workspace/private-library/' + record).status_code == 404
    assert bob.put('/api/workspace/outreach/shared-draft', json={'subject': 'x', 'body': 'x'}).status_code == 409
    assert bob.post('/api/workspace/outreach/shared-draft/cancel').status_code == 409
    assert bob.post('/api/workspace/application', json={'job_id': 'shared-job', 'status': 'Withdrawn'}).status_code == 404
    assert bob.post('/api/workspace/contact/hr@acme.example/optout').status_code == 200
    assert bob.delete('/api/workspace/answer-memory').status_code == 200
    assert bob.post('/api/workspace/clear', json={'confirm': True}).status_code == 200
    after = alice.get('/api/workspace').json()
    assert after == before
    assert alice.get('/api/workspace/answer-memory').json()['answers'] == {'experience': 'ALICE-CANARY'}


def test_google_access_and_oauth_state_are_per_account(monkeypatch):
    monkeypatch.setenv('GOOGLE_CLIENT_ID', 'fixture')
    monkeypatch.setenv('GOOGLE_CLIENT_SECRET', 'fixture')
    alice, bob = join('alice@example.com'), join('bob@example.com')
    tenancy.tenant(alice.account).token.update(access_token='alice-token', account='alice@gmail.test', expires_at=time.time() + 3600)
    assert alice.get('/api/workspace').json()['google'] is True
    other = bob.get('/api/workspace').json()
    assert other['google'] is False and other['google_account'] == ''
    assert bob.post('/api/workspace/google/self-test', json={'confirm': True}).status_code == 409
    state = re.search(r'state=([^&]+)', alice.post('/api/workspace/google/connect').json()['url']).group(1)
    assert bob.get('/api/workspace/google/callback', params={'state': state, 'code': 'x'}).status_code == 400
    assert state in tenancy.tenant(alice.account).oauth_states
    bob.post('/api/workspace/google/disconnect')
    assert tenancy.tenant(alice.account).token['access_token'] == 'alice-token'


def test_remembered_tokens_and_records_use_different_keys():
    import vault
    from cryptography.fernet import InvalidToken
    a, b = (tenancy.tenant(join(e).account) for e in ('alice@example.com', 'bob@example.com'))
    with tenancy.use(a):
        a.directory.mkdir(parents=True, exist_ok=True)
        vault.store_token(w.db_path(), 'client', 'alice@gmail.test', 'refresh-secret')
        assert vault.load_token(w.db_path())['refresh_token'] == 'refresh-secret'
        assert tenancy.tenant_key('vault') != tenancy.tenant_key('library')
    assert b'refresh-secret' not in vault._encrypted_path(a.db).read_bytes()
    with tenancy.use(b):
        assert vault.load_token(w.db_path()) is None
        with pytest.raises(InvalidToken):
            vault.load_token(a.db)


def test_state_without_an_account_fails_closed():
    for access in (w.db_path, lambda: w.TOKEN.get('access_token'), w.SCAN_LOCK.locked, w.SCAN_CANCEL.set, lambda: tenancy.tenant_key('vault')):
        with pytest.raises(tenancy.TenantRequired):
            access()
    with pytest.raises(tenancy.TenantRequired), w.db():
        pass
    with pytest.raises(ValueError):
        tenancy.tenant('../escape')


def test_concurrent_requests_keep_their_own_account():
    clients = {name: join(name + '@example.com') for name in ('alice', 'bob', 'carol', 'dave')}
    wrong, barrier = [], threading.Barrier(len(clients))
    def run(name, client):
        barrier.wait()
        for number in range(12):
            value = f'{name}-{number}'
            client.put('/api/workspace/profile', json={'name': value})
            got = client.get('/api/workspace').json()['profile']['name']
            if got != value:
                wrong.append((value, got))
    threads = [threading.Thread(target=run, args=item) for item in clients.items()]
    for t in threads: t.start()
    for t in threads: t.join(60)
    assert not wrong and not any(t.is_alive() for t in threads)


def test_readiness_worker_threads_keep_the_account(monkeypatch):
    import forms
    alice, bob = join('alice@example.com'), join('bob@example.com')
    fill(alice, 'ALICE-CANARY')
    seen = []
    def fresh(job_id):
        seen.append(w.db_path())
        return forms.job_record(job_id)
    monkeypatch.setattr(forms, 'fresh_job', fresh)
    assert alice.get('/api/workspace/application-readiness').json()['items'][0]['route'] == 'official web form'
    assert bob.get('/api/workspace/application-readiness').json()['items'] == []
    assert seen == [tenancy.tenant(alice.account).db]


def test_scans_are_separate_and_globally_bounded(monkeypatch):
    alice, bob = join('alice@example.com'), join('bob@example.com')
    for client in (alice, bob):
        client.put('/api/workspace/profile', json={'name': 'x', 'boards': ['greenhouse:example']})
    entered, finish = threading.Event(), threading.Event()
    def search(query):
        entered.set(); finish.wait(10)
        return {'jobs': [], 'fetched': 0, 'errors': []}
    monkeypatch.setattr(w, 'search_jobs', search)
    monkeypatch.setattr(w, 'SCAN_SLOTS', threading.BoundedSemaphore(2))
    result = []
    thread = threading.Thread(target=lambda: result.append(alice.post('/api/workspace/scan').status_code))
    thread.start()
    assert entered.wait(5)
    assert alice.get('/api/workspace/scan-progress').json()['running'] is True
    assert bob.get('/api/workspace/scan-progress').json()['running'] is False
    assert bob.post('/api/workspace/cancel-scan').status_code == 409
    assert alice.post('/api/workspace/scan').status_code == 409
    finish.set(); thread.join(10)
    assert result == [200]
    assert bob.post('/api/workspace/scan').status_code == 200


def test_worker_isolates_failures_and_skips_disabled(monkeypatch):
    alice, bob, carol = (join(n + '@example.com') for n in ('alice', 'bob', 'carol'))
    with accounts.store(True) as c:
        c.execute("UPDATE users SET status='disabled' WHERE id=?", (carol.account,))
    ran, done, stop = [], threading.Event(), threading.Event()
    def scheduled():
        ran.append(tenancy.current().id)
        if len(set(ran)) >= 2: done.set()
        if tenancy.current().id == alice.account: raise RuntimeError('fixture failure')
    monkeypatch.setattr(w, 'scheduled_tick', scheduled)
    thread = threading.Thread(target=accounts.worker_loop, args=(stop, .05))
    thread.start()
    assert done.wait(10)
    stop.set(); thread.join(10)
    assert set(ran) == {alice.account, bob.account}
    actions = lambda client: {a['action'] for a in client.get('/api/workspace').json()['audit']}
    for _ in range(50):
        if 'worker.error' in actions(alice): break
        time.sleep(.05)
    assert 'worker.error' in actions(alice) and 'worker.error' not in actions(bob)


def test_invitations_are_bound_single_use_and_expire():
    code = accounts.issue_invite('alice@example.com')
    client = TestClient(w.app, headers=H)
    body = {'email': 'mallory@example.com', 'invite': code, 'password': PASSWORD}
    assert client.post('/api/auth/register', json=body).status_code == 403
    assert client.post('/api/auth/register', json={**body, 'email': 'alice@example.com', 'password': 'short'}).status_code == 422
    assert client.post('/api/auth/register', json={**body, 'email': ' Alice@Example.com '}).status_code == 200
    assert client.post('/api/auth/register', json={**body, 'email': 'alice@example.com'}).status_code == 403
    late = accounts.issue_invite('late@example.com')
    with accounts.store(True) as c:
        c.execute('UPDATE invites SET expires=0')
    assert client.post('/api/auth/register', json={**body, 'email': 'late@example.com', 'invite': late}).status_code == 403


def test_account_limit(monkeypatch):
    monkeypatch.setattr(accounts, 'MAX_ACCOUNTS', 1)
    join('alice@example.com')
    r = TestClient(w.app, headers=H).post('/api/auth/register', json={'email': 'bob@example.com', 'invite': accounts.issue_invite('bob@example.com'), 'password': PASSWORD})
    assert r.status_code == 409


def test_login_failures_are_uniform_and_throttled():
    join('alice@example.com')
    client = TestClient(w.app, headers=H)
    wrong = client.post('/api/auth/login', json={'email': 'alice@example.com', 'password': 'wrong'})
    unknown = client.post('/api/auth/login', json={'email': 'nobody@example.com', 'password': 'wrong'})
    assert (wrong.status_code, wrong.json()) == (unknown.status_code, unknown.json()) == (401, {'detail': accounts.SIGN_IN})
    good = {'email': 'alice@example.com', 'password': PASSWORD}
    assert client.post('/api/auth/login', json=good).status_code == 200
    codes = [client.post('/api/auth/login', json={**good, 'password': 'wrong'}).status_code for _ in range(accounts.MAX_FAILURES + 1)]
    assert codes == [401] * accounts.MAX_FAILURES + [429]
    assert client.post('/api/auth/login', json=good).status_code == 429


def test_session_cookie_expiry_logout_and_disable():
    alice, root = join('alice@example.com'), join('root@example.com', 'admin')
    r = TestClient(w.app, headers=H).post('/api/auth/login', json={'email': 'alice@example.com', 'password': PASSWORD})
    cookie = r.headers['set-cookie'].lower()
    assert 'httponly' in cookie and 'samesite=lax' in cookie
    token = alice.cookies[accounts.COOKIE]
    raw = b''.join(p.read_bytes() for p in tenancy.accounts_dir().glob('accounts.sqlite3*'))
    assert token.encode() not in raw and PASSWORD.encode() not in raw and alice.recovery.encode() not in raw
    alice.post('/api/auth/logout')
    assert TestClient(w.app, cookies={accounts.COOKIE: token}).get('/api/workspace').status_code == 401
    alice.post('/api/auth/login', json={'email': 'alice@example.com', 'password': PASSWORD})
    assert alice.get('/api/workspace').status_code == 200
    with accounts.store(True) as c:
        c.execute('UPDATE sessions SET seen=? WHERE user_id=?', (time.time() - accounts.IDLE_SECONDS - 1, alice.account))
    assert alice.get('/api/workspace').status_code == 401
    alice.post('/api/auth/login', json={'email': 'alice@example.com', 'password': PASSWORD})
    assert root.post(f'/api/admin/users/{alice.account}/status', json={'active': False}).status_code == 200
    assert alice.get('/api/workspace').status_code == 401
    assert alice.post('/api/auth/login', json={'email': 'alice@example.com', 'password': PASSWORD}).status_code == 401


def test_existing_session_stops_working_when_account_is_not_active():
    alice = join('alice@example.com')
    for status in ('disabled', 'deleting'):
        with accounts.store(True) as c:
            c.execute('UPDATE users SET status=? WHERE id=?', (status, alice.account))
        assert alice.get('/api/workspace').status_code == 401


def test_password_change_and_recovery_revoke_sessions():
    alice, second = join('alice@example.com'), TestClient(w.app, headers=H)
    second.post('/api/auth/login', json={'email': 'alice@example.com', 'password': PASSWORD})
    assert alice.post('/api/account/password', json={'current': 'wrong', 'password': 'another long secret'}).status_code == 403
    assert alice.post('/api/account/password', json={'current': PASSWORD, 'password': 'another long secret'}).status_code == 200
    assert second.get('/api/workspace').status_code == 401 and alice.get('/api/workspace').status_code == 200
    body = {'email': 'alice@example.com', 'recovery': alice.recovery, 'password': 'third long secret'}
    assert second.post('/api/auth/recover', json={**body, 'recovery': 'wrong'}).status_code == 401
    assert second.post('/api/auth/recover', json=body).status_code == 200
    assert alice.get('/api/workspace').status_code == 401
    assert second.post('/api/auth/recover', json=body).status_code == 401  # single use
    assert second.post('/api/auth/login', json={'email': 'alice@example.com', 'password': 'third long secret'}).status_code == 200


def test_cross_site_and_stale_tab_writes_are_refused():
    alice, bob = join('alice@example.com'), join('bob@example.com')
    body = {'name': 'changed'}
    assert alice.put('/api/workspace/profile', json=body, headers={'Origin': 'https://evil.example'}).status_code == 403
    bare = TestClient(w.app, cookies={accounts.COOKIE: alice.cookies[accounts.COOKIE]})
    assert bare.put('/api/workspace/profile', json=body).status_code == 403
    assert bare.post('/api/auth/logout').status_code == 403
    assert bob.put('/api/workspace/profile', json=body, headers={'X-CareerPilot-Account': alice.account}).status_code == 409
    assert bob.get('/api/workspace').json()['profile']['name'] == ''
    assert alice.get('/api/workspace', headers={'Host': 'public.example'}).status_code == 403


def test_admin_routes_need_admin_and_hide_workspace_content():
    alice, root = join('alice@example.com'), join('root@example.com', 'admin')
    fill(alice, 'ALICE-CANARY')
    for method, path in routes():
        if path.startswith('/api/admin/'):
            assert alice.request(method, path, json={'email': 'x@example.com', 'active': False}).status_code == 403
    listing = root.get('/api/admin/users')
    assert listing.status_code == 200 and 'ALICE-CANARY' not in listing.text and 'password' not in listing.text
    assert root.post(f'/api/admin/users/{root.account}/status', json={'active': False}).status_code == 409


def test_export_is_readable_and_excludes_credentials():
    alice = join('alice@example.com')
    fill(alice, 'ALICE-CANARY')
    tenancy.tenant(alice.account).token['access_token'] = 'live-token'
    data = alice.get('/api/account/export')
    tables = data.json()['workspace']
    assert {'text': 'ALICE-CANARY', 'label': 'ALICE-CANARY'} in [r['payload'] for r in tables['private_library']]
    assert tables['planning'][0]['notes'] == 'ALICE-CANARY'
    assert 'live-token' not in data.text and 'recovery' not in data.text


def test_deletion_removes_only_that_account():
    alice, bob = join('alice@example.com'), join('bob@example.com')
    fill(alice, 'ALICE-CANARY'); fill(bob, 'BOB-CANARY')
    folder = tenancy.tenant(alice.account).directory
    assert folder.exists()
    assert alice.post('/api/account/delete', json={'password': 'wrong', 'confirm': True}).status_code == 403
    assert alice.post('/api/account/delete', json={'password': PASSWORD}).status_code == 422
    r = alice.post('/api/account/delete', json={'password': PASSWORD, 'confirm': True})
    assert r.status_code == 200 and r.json()['complete'] is True
    assert not folder.exists() and alice.get('/api/workspace').status_code == 401
    assert bob.get('/api/workspace').json()['profile']['name'] == 'BOB-CANARY'
    with accounts.store() as c:
        assert not c.execute('SELECT 1 FROM users WHERE id=?', (alice.account,)).fetchone()
        assert not c.execute('SELECT 1 FROM security_log WHERE user_id=?', (alice.account,)).fetchone()
    with pytest.raises(tenancy.TenantRequired), tenancy.use(tenancy.tenant(alice.account)), w.db():
        pass
    assert not folder.exists()


def test_interrupted_deletion_is_retried():
    alice = join('alice@example.com'); fill(alice, 'ALICE-CANARY')
    tenant = tenancy.tenant(alice.account)
    with accounts.store(True) as c:
        c.execute("UPDATE users SET status='deleting' WHERE id=?", (alice.account,))
    stop = threading.Event()
    thread = threading.Thread(target=accounts.worker_loop, args=(stop, .05)); thread.start()
    for _ in range(100):
        if not tenant.directory.exists(): break
        time.sleep(.05)
    stop.set(); thread.join(10)
    assert not tenant.directory.exists()


def test_rate_and_storage_limits(monkeypatch):
    alice, bob = join('alice@example.com'), join('bob@example.com')
    monkeypatch.setattr(accounts, 'MAX_DB_BYTES', 1)
    alice.get('/api/workspace')
    assert alice.put('/api/workspace/profile', json={'name': 'x'}).status_code == 507
    assert alice.post('/api/workspace/clear', json={'confirm': True}).status_code == 200
    monkeypatch.setattr(accounts, 'REQUESTS_PER_MINUTE', 3)
    assert 429 in [alice.get('/api/workspace/scan-progress').status_code for _ in range(4)]
    assert bob.get('/api/workspace/scan-progress').status_code == 200


def test_wrong_master_key_stops_startup(monkeypatch, tmp_path):
    other = tmp_path / 'other.key'
    other.write_bytes(base64.urlsafe_b64encode(secrets.token_bytes(32)))
    monkeypatch.setenv('CAREERPILOT_MASTER_KEY_FILE', str(other))
    with pytest.raises(RuntimeError):
        accounts.startup()


def test_import_copies_and_reencrypts_a_single_user_workspace(tmp_path, monkeypatch):
    from cryptography.fernet import Fernet
    alice = join('alice@example.com')
    source, key = tmp_path / 'old.sqlite3', tmp_path / 'old.key'
    key.write_bytes(Fernet.generate_key())
    folder = monkeypatch.context()
    with folder as m:  # build the source with the real single-user code path
        m.delenv('CAREERPILOT_ACCOUNTS_DIR')
        m.setattr(w, 'DB', source)
        m.setenv('CAREERPILOT_LIBRARY_KEY_FILE', str(key))
        old = TestClient(w.app, headers=H)
        assert old.get('/api/account').status_code == 404 and old.get('/login').status_code == 404
        old.put('/api/workspace/profile', json={'name': 'Existing owner'})
        old.put('/api/workspace/answer-memory', json={'answers': {'education': 'BTech'}, 'confirm': True})
    before = source.read_bytes()
    with pytest.raises(ValueError, match='library-key'):
        accounts_admin.import_workspace(accounts, 'alice@example.com', source)
    accounts_admin.import_workspace(accounts, 'alice@example.com', source, key)
    assert source.read_bytes() == before
    assert alice.get('/api/workspace').json()['profile']['name'] == 'Existing owner'
    assert alice.get('/api/workspace/answer-memory').json()['answers'] == {'education': 'BTech'}
    with pytest.raises(ValueError, match='already contains'):
        accounts_admin.import_workspace(accounts, 'alice@example.com', source, key)


def test_operator_paths_must_be_separate(tmp_path, monkeypatch):
    monkeypatch.setenv('CAREERPILOT_ACCOUNTS_DIR', 'restored-by-monkeypatch')
    monkeypatch.setenv('CAREERPILOT_MASTER_KEY_FILE', 'restored-by-monkeypatch')
    for root, key in ((tmp_path / 'a', tmp_path / 'a' / 'k'), (accounts_admin.ROOT / 'x', tmp_path / 'k'), (tmp_path / 'a', accounts_admin.ROOT / 'k')):
        with pytest.raises(ValueError):
            accounts_admin.environment(root, key)


def test_google_jobs_limits_are_per_account_and_answers_are_shared(monkeypatch, tmp_path):
    import google_jobs
    path = tmp_path / 'serpapi.txt'
    path.write_text('a' * 64)
    monkeypatch.setenv('CAREERPILOT_SERPAPI_KEY_FILE', str(path))
    monkeypatch.setattr(google_jobs, 'searches_left', lambda secret: 200)
    asked = []
    row = {'title': 'Software Engineer Intern', 'company_name': 'Orchid Labs', 'location': 'India', 'description': 'Python',
           'apply_options': [{'title': 'Orchid', 'link': 'https://careers.orchidlabs.com/1'}]}
    monkeypatch.setattr(google_jobs, 'ask', lambda secret, phrase, india: asked.append(phrase) or [google_jobs.convert(row)])
    settings = {'skills': ['Python'], 'role': 'Software Engineer', 'location': 'India', 'level': 'intern', 'google_jobs': True}
    alice, bob = join('gja@example.com'), join('gjb@example.com')
    for person, searches, cached in ((alice, 1, 0), (bob, 0, 1)):
        assert person.put('/api/workspace/profile', json=settings).status_code == 200
        report = person.post('/api/workspace/scan').json()
        assert report['status'] == 'complete' and report['matched'] == 1
        assert (report['google_jobs']['searches'], report['google_jobs']['cached']) == (searches, cached)
    with google_jobs.store() as c:
        who = [r[0] for r in c.execute('SELECT who FROM spent')]
    assert len(asked) == len(who) == 1 and who[0] != 'local'
