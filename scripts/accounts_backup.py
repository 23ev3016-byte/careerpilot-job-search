"""Encrypted backup and restore of the accounts directory.

File layout: magic, 16-byte salt, 7-byte nonce prefix, then length-prefixed AES-GCM
chunks. Each nonce carries a counter and a last-chunk flag, so reordered, missing
or altered data fails to decrypt.
"""
import base64, os, re, secrets, shutil, sqlite3, struct, tempfile, zipfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import tenancy

MAGIC = b'CAREERPILOT-BACKUP-1\n'
CHUNK = 1024 * 1024
MEMBER = re.compile(r'accounts\.sqlite3|tenants/[0-9a-f]{32}/workspace\.sqlite3(\.oauth\.enc)?')
NAME = re.compile(r'careerpilot-\d{8}T\d{12}Z-[0-9a-f]{4}\.cpbackup')


def _cipher(salt):
    return AESGCM(base64.urlsafe_b64decode(tenancy.derive('backup:' + salt.hex())))


def _nonce(prefix, counter, last):
    return prefix + struct.pack('>IB', counter, last)


def _encrypt(source, target):
    salt, prefix = secrets.token_bytes(16), secrets.token_bytes(7)
    cipher, counter = _cipher(salt), 0
    target.write(MAGIC + salt + prefix)
    chunk = source.read(CHUNK)
    while True:
        following = source.read(CHUNK)
        sealed = cipher.encrypt(_nonce(prefix, counter, not following), chunk, MAGIC)
        target.write(struct.pack('>I', len(sealed)) + sealed)
        if not following:
            return
        chunk, counter = following, counter + 1


def _decrypt(source, target):
    if source.read(len(MAGIC)) != MAGIC:
        raise ValueError('Not a CareerPilot backup')
    salt, prefix = source.read(16), source.read(7)
    cipher, counter = _cipher(salt), 0
    header = source.read(4)
    while True:
        if len(header) != 4 or not 16 <= struct.unpack('>I', header)[0] <= CHUNK + 16:
            raise ValueError('Backup is incomplete or damaged')
        sealed = source.read(struct.unpack('>I', header)[0])
        header = source.read(4)
        try:
            target.write(cipher.decrypt(_nonce(prefix, counter, not header), sealed, MAGIC))
        except InvalidTag:
            raise ValueError('Backup is damaged or was made with a different master key') from None
        if not header:
            return
        counter += 1


def _copy_database(source, target):
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True, timeout=15)) as old, closing(sqlite3.connect(target)) as new:
        old.backup(new)


def _check_database(path):
    with closing(sqlite3.connect(path)) as c:
        if c.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or c.execute('PRAGMA foreign_key_check').fetchone():
            raise ValueError(f'Database failed its integrity check: {path.name}')


def _unpack(backup, folder):
    """Decrypt, extract and check every database. Returns the number of accounts."""
    archive = folder / 'archive.zip'
    with backup.open('rb') as source, archive.open('wb') as target:
        _decrypt(source, target)
    out = folder / 'data'
    out.mkdir()
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if not MEMBER.fullmatch(info.filename):
                raise ValueError('Unexpected file in backup')
            path = out / info.filename
            path.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as source, path.open('wb') as target:
                shutil.copyfileobj(source, target)
            if path.suffix == '.sqlite3':
                _check_database(path)
    archive.unlink()
    with closing(sqlite3.connect(out / 'accounts.sqlite3')) as c:
        return c.execute('SELECT COUNT(*) FROM users').fetchone()[0]


def create(destination, keep=None):
    """Safe while the server runs. The finished file is decrypted and checked before it is kept."""
    root = tenancy.accounts_dir()
    if not (root / 'accounts.sqlite3').is_file():
        raise ValueError('No account data to back up')
    destination = Path(destination).expanduser().resolve()
    if destination == root or root in destination.parents:
        raise ValueError('Save backups outside the account data directory')
    if keep is not None and keep < 1:
        raise ValueError('Keep at least one backup')
    destination.mkdir(parents=True, exist_ok=True)
    name = f"careerpilot-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}-{secrets.token_hex(2)}.cpbackup"
    final, partial = destination / name, destination / (name + '.partial')
    # Plain copies stay beside the plain originals, never in the destination.
    with tempfile.TemporaryDirectory(prefix='.backup-', dir=root) as tmp:
        tmp = Path(tmp)
        with zipfile.ZipFile(tmp / 'new.zip', 'w', zipfile.ZIP_DEFLATED) as z:
            copy = tmp / 'copy.sqlite3'
            _copy_database(root / 'accounts.sqlite3', copy)
            z.write(copy, 'accounts.sqlite3')
            with closing(sqlite3.connect(copy)) as c:
                users = [r[0] for r in c.execute("SELECT id FROM users WHERE status<>'deleting'")]
            for user in users:
                folder = root / 'tenants' / user
                if (folder / 'workspace.sqlite3').is_file():
                    copy.unlink()
                    _copy_database(folder / 'workspace.sqlite3', copy)
                    z.write(copy, f'tenants/{user}/workspace.sqlite3')
                token = folder / 'workspace.sqlite3.oauth.enc'
                if token.is_file():
                    z.write(token, f'tenants/{user}/workspace.sqlite3.oauth.enc')
        try:
            with (tmp / 'new.zip').open('rb') as source, partial.open('xb') as target:
                _encrypt(source, target)
                target.flush()
                os.fsync(target.fileno())
            check = tmp / 'check'
            check.mkdir()
            accounts = _unpack(partial, check)
            os.replace(partial, final)
        finally:
            partial.unlink(missing_ok=True)
    if keep:
        for old in sorted(p for p in destination.iterdir() if NAME.fullmatch(p.name))[:-keep]:
            old.unlink()
    return final, accounts


def check(backup):
    """Open a backup in a temporary folder and return the number of accounts. Nothing is kept."""
    with tempfile.TemporaryDirectory(prefix='careerpilot-check-') as tmp:
        return _unpack(Path(backup).expanduser().resolve(), Path(tmp))


def restore(backup):
    """Restore into a missing or empty data directory. Never overwrites existing data."""
    root, backup = tenancy.accounts_dir(), Path(backup).expanduser().resolve()
    if not backup.is_file():
        raise ValueError('Backup file not found')
    if root.exists() and any(root.iterdir()):
        raise ValueError('Data directory is not empty. Stop the server and move it away first')
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.restore-', dir=root.parent) as tmp:
        accounts = _unpack(backup, Path(tmp))
        with closing(sqlite3.connect(Path(tmp) / 'data' / 'accounts.sqlite3')) as c:
            c.execute('DELETE FROM sessions')  # old sign-ins must not come back
            c.commit()
        if root.exists():
            root.rmdir()
        os.replace(Path(tmp) / 'data', root)
    return accounts
