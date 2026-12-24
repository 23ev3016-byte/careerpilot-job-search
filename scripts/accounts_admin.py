"""Operate the invited-account server from the command line."""
import argparse, base64, os, secrets, sqlite3, subprocess, sys
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def environment(root, key):
    root, key = Path(root).expanduser().resolve(), Path(key).expanduser().resolve()
    if any(p == ROOT or ROOT in p.parents for p in (root, key)):
        raise ValueError('Keep account data and the master key outside the source repository')
    if root == key.parent or root in key.parents:
        raise ValueError('Keep the master key outside the account data directory')
    os.environ.update(CAREERPILOT_ACCOUNTS_DIR=str(root), CAREERPILOT_MASTER_KEY_FILE=str(key))
    return root, key


def init(key):
    key.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(base64.urlsafe_b64encode(secrets.token_bytes(32)))


def find_user(accounts, email):
    with accounts.store() as c:
        row = c.execute('SELECT * FROM users WHERE email=?', (accounts.normal_email(email),)).fetchone()
    if not row:
        raise ValueError('Unknown account')
    return row


def import_workspace(accounts, email, source, library_key=None):
    """Copy a single-user database into an unused account. The source is opened read-only."""
    import tenancy
    from cryptography.fernet import Fernet
    source = Path(source).expanduser().resolve()
    if not source.is_file():
        raise ValueError('Source database not found')
    target = tenancy.tenant(find_user(accounts, email)['id'])
    with tenancy.use(target):
        new = Fernet(tenancy.tenant_key('library'))
        with accounts.w.db() as c:
            if c.execute('SELECT (SELECT COUNT(*) FROM jobs)+(SELECT COUNT(*) FROM settings)+(SELECT COUNT(*) FROM applications)').fetchone()[0]:
                raise ValueError('The account workspace already contains data')
    temporary = target.directory / 'import.sqlite3'
    temporary.unlink(missing_ok=True)
    try:
        with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as old, closing(sqlite3.connect(temporary)) as copy:
            old.backup(copy)
            if copy.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('Source database failed its integrity check')
            tables = {r[0] for r in copy.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {'settings', 'jobs', 'applications'} <= tables:
                raise ValueError('Source is not a CareerPilot workspace')
            rows = copy.execute('SELECT id,payload FROM private_library').fetchall() if 'private_library' in tables else []
            if rows and not library_key:
                raise ValueError('Encrypted records found; provide --library-key')
            if rows:
                old_key = Fernet(Path(library_key).expanduser().read_bytes().strip())
                for identifier, payload in rows:
                    copy.execute('UPDATE private_library SET payload=? WHERE id=?', (new.encrypt(old_key.decrypt(payload)), identifier))
                copy.commit()
        os.replace(temporary, target.db)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--root', default=Path.home() / '.careerpilot-accounts')
    cli.add_argument('--key', default=Path.home() / '.careerpilot-keys' / 'master.key')
    sub = cli.add_subparsers(dest='command', required=True)
    sub.add_parser('init', help='create the master key; never overwrites one')
    p = sub.add_parser('invite'); p.add_argument('email'); p.add_argument('--admin', action='store_true')
    for name in ('disable', 'enable', 'reset-recovery'):
        sub.add_parser(name).add_argument('email')
    p = sub.add_parser('import-workspace', help='stop the server first'); p.add_argument('email'); p.add_argument('source'); p.add_argument('--library-key')
    p = sub.add_parser('backup', help='encrypted copy; safe while the server runs'); p.add_argument('destination'); p.add_argument('--keep', type=int)
    sub.add_parser('restore', help='into a missing or empty data directory').add_argument('file')
    p = sub.add_parser('run'); p.add_argument('--port', type=int, default=8003); p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--origin', help='public HTTPS address, for example https://jobs.example.org')
    p.add_argument('--cert'); p.add_argument('--cert-key')
    args = cli.parse_args()
    try:
        root, key = environment(args.root, args.key)
        if args.command == 'init':
            init(key)
            print(f'Master key created at {key}. Back it up separately: encrypted records cannot be read without it.')
            return 0
        if not key.is_file():
            raise ValueError('Run init first')
        if args.command == 'run':
            if not 1024 <= args.port <= 65535:
                raise ValueError('Invalid port')
            env = {k: v for k, v in os.environ.items() if k not in ('CAREERPILOT_DB', 'CAREERPILOT_AUTH_FILE', 'CAREERPILOT_VAULT_KEY_FILE', 'CAREERPILOT_LIBRARY_KEY_FILE')}
            if bool(args.cert) != bool(args.cert_key):
                raise ValueError('Provide both --cert and --cert-key')
            if (args.cert or args.host != '127.0.0.1') and not args.origin:
                raise ValueError('Provide --origin for HTTPS or a non-loopback address')
            if args.host != '127.0.0.1' and not args.cert:
                raise ValueError('A non-loopback address needs --cert. Behind an HTTPS proxy keep the default host')
            if (key.parent / 'serpapi.txt').is_file():  # optional Google Jobs search
                env.setdefault('CAREERPILOT_SERPAPI_KEY_FILE', str(key.parent / 'serpapi.txt'))
            env.pop('CAREERPILOT_PUBLIC_ORIGIN', None)
            env.pop('CAREERPILOT_DEMO', None)
            base = f'http://127.0.0.1:{args.port}'
            if args.origin:
                os.environ['CAREERPILOT_PUBLIC_ORIGIN'] = args.origin
                import tenancy
                base = env['CAREERPILOT_PUBLIC_ORIGIN'] = tenancy.public_origin()
            env['CAREERPILOT_GOOGLE_REDIRECT'] = base + '/api/workspace/google/callback'
            tls = ['--ssl-certfile', args.cert, '--ssl-keyfile', args.cert_key] if args.cert else []
            print(f'Accounts server: {base}/login', flush=True)
            return subprocess.call([sys.executable, '-m', 'uvicorn', 'workspace:app', '--host', args.host, '--port', str(args.port), *tls,
                                    '--workers', '1', '--no-access-log', '--no-proxy-headers'], cwd=ROOT, env=env)
        if args.command in ('backup', 'restore'):
            from scripts import accounts_backup
            if args.command == 'backup':
                path, count = accounts_backup.create(args.destination, args.keep)
                print(f'Backup of {count} account(s) written and verified: {path}')
            else:
                print(f'Restored {accounts_backup.restore(args.file)} account(s). Everyone must sign in again.')
            return 0
        import workspace  # registers routes in the required order
        import accounts
        accounts.startup()
        if args.command == 'invite':
            print('Single-use invitation, valid 7 days:', accounts.issue_invite(args.email, 'admin' if args.admin else 'user'))
        elif args.command == 'import-workspace':
            import_workspace(accounts, args.email, args.source, args.library_key)
            print('Workspace copied. The original database is unchanged.')
        else:
            user = find_user(accounts, args.email)
            if user['status'] == 'deleting':
                raise ValueError('Account is being deleted')
            with accounts.store(True) as c:
                if args.command == 'reset-recovery':
                    code = accounts.new_code()
                    c.execute('UPDATE users SET recovery=? WHERE id=?', (accounts.digest(code), user['id']))
                    print('New recovery code. Verify the person before sharing it:', code)
                else:
                    c.execute('UPDATE users SET status=? WHERE id=?', ('active' if args.command == 'enable' else 'disabled', user['id']))
                    if args.command == 'disable':
                        c.execute('DELETE FROM sessions WHERE user_id=?', (user['id'],))
                accounts.log(c, 'operator.' + args.command, user['id'])
        return 0
    except Exception as exc:
        cli.exit(1, str(getattr(exc, 'detail', exc)) + '\n')


if __name__ == '__main__':
    sys.exit(main())
