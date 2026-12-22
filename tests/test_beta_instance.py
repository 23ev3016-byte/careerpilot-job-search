from pathlib import Path
import json
import pytest
from scripts.beta_instance import provision,instance_env,validate
from private_auth import check_header
import base64

def header(user,password):
    return 'Basic '+base64.b64encode(f'{user}:{password}'.encode()).decode()

def test_isolated_configuration(tmp_path,monkeypatch):
    monkeypatch.setenv('GOOGLE_CLIENT_SECRET','must-not-inherit')
    monkeypatch.setenv('CAREERPILOT_DB','must-not-inherit')
    alice=provision(tmp_path,'alice',8101,'alice-example-password')
    bob=provision(tmp_path,'bob',8102,'bob-example-password')
    pa,ea=instance_env(tmp_path,'alice')
    pb,eb=instance_env(tmp_path,'bob')
    assert (pa,pb)==(8101,8102)
    assert ea['CAREERPILOT_DB']!=eb['CAREERPILOT_DB']
    assert 'GOOGLE_CLIENT_SECRET' not in ea
    assert (alice/'vault.key').read_bytes()!=(bob/'vault.key').read_bytes()
    assert (alice/'library.key').read_bytes()!=(bob/'library.key').read_bytes()
    assert check_header(header('alice','alice-example-password'),ea['CAREERPILOT_AUTH_FILE'])
    assert not check_header(header('alice','alice-example-password'),eb['CAREERPILOT_AUTH_FILE'])
    assert ea['CAREERPILOT_AUTO_RESTORE']=='0'
    with pytest.raises(FileExistsError):provision(tmp_path,'alice',8103,'different-password')

def test_unsafe_names_and_missing_keys(tmp_path):
    with pytest.raises(ValueError):validate(tmp_path,'../escape')
    with pytest.raises(ValueError):validate(tmp_path,'public-catalogue')
    with pytest.raises(ValueError):provision(tmp_path,'alice',80,'alice-example-password')
    a=provision(tmp_path,'alice',8101,'alice-example-password')
    (a/'library.key').unlink()
    with pytest.raises(ValueError):instance_env(tmp_path,'alice')
