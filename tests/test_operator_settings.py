"""Optional services read from private files, backup checks, the privacy page and the sign-in address limit."""
import json, smtplib
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import workspace as w
import accounts, tenancy
from scripts import accounts_admin as admin

REDIRECT = 'https://jobs.example.org/api/workspace/google/callback'
CLIENT = {'client_id': '123-abc.apps.googleusercontent.com', 'client_secret': 'fixture', 'redirect_uris': [REDIRECT]}


def test_google_client_file_is_checked():
    assert admin.google_settings('\ufeff' + json.dumps({'web': CLIENT}), REDIRECT) == {'client_id': CLIENT['client_id'], 'client_secret': 'fixture'}
    for bad in ('', '[]', json.dumps({'installed': CLIENT}), json.dumps({'web': CLIENT | {'client_id': 'x'}})):
        with pytest.raises(ValueError):
            admin.google_settings(bad, REDIRECT)
    with pytest.raises(ValueError, match='redirect'):
        admin.google_settings(json.dumps({'web': CLIENT | {'redirect_uris': []}}), REDIRECT)


def test_mail_password_is_checked_without_sending(monkeypatch):
    calls = []

    class Server:
        def __init__(self, host, port, timeout): calls.append((host, port))
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def starttls(self, context): calls.append('tls')
        def login(self, user, password):
            calls.append('login')
            if password != 'abcdefgh':
                raise smtplib.SMTPAuthenticationError(535, b'no')
    monkeypatch.setattr(smtplib, 'SMTP', Server)
    assert admin.mail_settings('{"user":"a@example.org","password":"abcd efgh"}') == {'user': 'a@example.org', 'password': 'abcdefgh'}
    assert calls == [('smtp.gmail.com', 587), 'tls', 'login']
    with pytest.raises(ValueError, match='refused'):
        admin.mail_settings('{"user":"a@example.org","password":"wrong"}')
    with pytest.raises(ValueError, match='missing'):
        admin.mail_settings('{"user":"a@example.org"}')


def test_saved_settings_reach_the_server_environment(tmp_path):
    env = {}
    admin.service_settings(tmp_path, env)
    assert env == {}
    admin.save_private(tmp_path / 'google.json', {'client_id': 'old', 'client_secret': 'old'})
    admin.save_private(tmp_path / 'google.json', {'client_id': 'id', 'client_secret': 'secret'})
    admin.save_private(tmp_path / 'mail.json', {'user': 'a@example.org', 'password': 'p'})
    admin.service_settings(tmp_path, env)
    assert env['GOOGLE_CLIENT_ID'] == 'id' and env['CAREERPILOT_SMTP_FROM'] == 'a@example.org' and env['CAREERPILOT_SMTP_PASSWORD'] == 'p'
    assert sorted(p.name for p in tmp_path.iterdir()) == ['google.json', 'mail.json']


@pytest.fixture
def server(tmp_path, monkeypatch):
    root, key = tmp_path / 'data', tmp_path / 'keys' / 'master.key'
    admin.init(key)
    monkeypatch.setenv('CAREERPILOT_ACCOUNTS_DIR', str(root))
    monkeypatch.setenv('CAREERPILOT_MASTER_KEY_FILE', str(key))
    monkeypatch.setattr(accounts, '_by_address', {})
    accounts.startup()
    return root


def test_backup_can_be_checked_without_restoring(server, tmp_path):
    from scripts import accounts_backup
    made, count = accounts_backup.create(tmp_path / 'copies')
    assert accounts_backup.check(made) == count == 0
    made.write_bytes(made.read_bytes()[:-5])
    with pytest.raises(ValueError):
        accounts_backup.check(made)


def test_privacy_page_needs_no_sign_in_and_is_linked(server):
    client = TestClient(w.app)
    assert 'Privacy notice' in client.get('/privacy').text
    assert 'href="/privacy"' in client.get('/login').text


def test_proxy_address_is_used_only_from_this_machine(monkeypatch):
    request = lambda peer: SimpleNamespace(client=SimpleNamespace(host=peer), headers={'x-forwarded-for': '1.1.1.1, 203.0.113.9'})
    monkeypatch.setattr(tenancy, 'public_origin', lambda: 'https://jobs.example.org')
    assert accounts.client_address(request('127.0.0.1')) == '203.0.113.9'
    assert accounts.client_address(request('198.51.100.7')) == '198.51.100.7'
    monkeypatch.setattr(tenancy, 'public_origin', lambda: None)
    assert accounts.client_address(request('127.0.0.1')) == '127.0.0.1'


def test_one_address_cannot_lock_everyone_out(server, monkeypatch):
    monkeypatch.setattr(accounts, 'MAX_ATTEMPTS_ADDRESS', 3)
    monkeypatch.setattr(accounts, 'client_address', lambda request: request.headers.get('x-test'))
    client = TestClient(w.app, headers={'x-careerpilot': 'local'})
    attempt = lambda who, n: client.post('/api/auth/login', headers={'x-test': who}, json={'email': f'{who}{n}@example.org', 'password': 'wrong password'}).status_code
    assert [attempt('a', n) for n in range(5)] == [401, 401, 401, 429, 429]
    assert attempt('b', 0) == 401
    with accounts.store() as c:
        assert c.execute('SELECT COUNT(*) FROM attempts').fetchone()[0] == 4  # blocked tries do not use the overall limit
