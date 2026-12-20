import os
import pytest
from cryptography.fernet import Fernet,InvalidToken
import vault
def test_encrypted_vault(tmp_path,monkeypatch):
    db=tmp_path/'workspace.sqlite3'
    key=tmp_path/'key'
    key.write_bytes(Fernet.generate_key())
    monkeypatch.setenv('CAREERPILOT_VAULT_KEY_FILE',str(key))
    vault.store_token(db,'client','owner@example.com','test-refresh-secret')
    target=vault._encrypted_path(db)
    assert b'test-refresh-secret' not in target.read_bytes()
    assert vault.load_token(db)['refresh_token']=='test-refresh-secret'
    if os.name=='posix':assert target.stat().st_mode & 0o077==0
    key.write_bytes(Fernet.generate_key())
    with pytest.raises(InvalidToken):vault.load_token(db)
    vault.forget_token(db)
    assert not target.exists()
