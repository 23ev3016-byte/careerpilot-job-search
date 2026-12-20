"""Optional Windows Credential Manager storage, never plaintext files."""
import sys,json,hashlib
def _backend():
    if sys.platform!='win32':raise RuntimeError('Windows Credential Manager required')
    from keyring.backends.Windows import WinVaultKeyring
    return WinVaultKeyring()
def _key(path):return hashlib.sha256(str(path.resolve()).encode()).hexdigest()
SERVICE='CareerPilot AI OAuth'
def store_token(path,client_id,account,refresh_token):
    if not refresh_token:raise ValueError('No refresh token returned')
    _backend().set_password(SERVICE,_key(path),json.dumps({'client_id':client_id,'account':account,'refresh_token':refresh_token}))
def load_token(path):
    raw=_backend().get_password(SERVICE,_key(path))
    return json.loads(raw) if raw else None
def forget_token(path):
    if sys.platform!='win32':return
    b=_backend()
    if b.get_password(SERVICE,_key(path)) is not None:b.delete_password(SERVICE,_key(path))
