"""Opt-in Windows vault or encrypted private-server credential file."""
import sys,json,hashlib,os,tempfile
from pathlib import Path
import tenancy
def _backend():
    if sys.platform!='win32':raise RuntimeError('Windows Credential Manager required')
    from keyring.backends.Windows import WinVaultKeyring
    return WinVaultKeyring()
def _key(path):return hashlib.sha256(str(path.resolve()).encode()).hexdigest()
SERVICE='CareerPilot AI OAuth'
def _encrypted_path(path):return path.with_name(path.name+'.oauth.enc')
def _cipher():
    from cryptography.fernet import Fernet
    key=tenancy.tenant_key('vault') or Path(os.environ['CAREERPILOT_VAULT_KEY_FILE']).read_bytes().strip()
    return Fernet(key)
def _cloud_enabled():return tenancy.multi_user() or bool(os.environ.get('CAREERPILOT_VAULT_KEY_FILE'))
def store_token(path,client_id,account,refresh_token):
    if not refresh_token:raise ValueError('No refresh token returned')
    raw=json.dumps({'client_id':client_id,'account':account,'refresh_token':refresh_token})
    if not _cloud_enabled():
        _backend().set_password(SERVICE,_key(path),raw)
        return
    encrypted=_cipher().encrypt(raw.encode())
    target=_encrypted_path(path)
    target.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(prefix='.oauth-',dir=target.parent)
    try:
        with os.fdopen(fd,'wb') as stream:
            stream.write(encrypted);stream.flush();os.fsync(stream.fileno())
        os.replace(temp,target)
    finally:
        if os.path.exists(temp):os.unlink(temp)
def load_token(path):
    if _cloud_enabled():
        target=_encrypted_path(path)
        return json.loads(_cipher().decrypt(target.read_bytes())) if target.exists() else None
    raw=_backend().get_password(SERVICE,_key(path))
    return json.loads(raw) if raw else None
def forget_token(path):
    # Deletion must work even if the encryption key has been removed.
    _encrypted_path(path).unlink(missing_ok=True)
    if sys.platform!='win32' or tenancy.multi_user():return
    b=_backend()
    if b.get_password(SERVICE,_key(path)) is not None:b.delete_password(SERVICE,_key(path))
