import base64,json
from fastapi.testclient import TestClient
import private_auth
import workspace as w
def test_private_instance_guard(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'db.sqlite3')
    auth=tmp_path/'owner.auth.json'
    salt=b'a'*16
    auth.write_text(json.dumps({'username':'owner','salt':salt.hex(),'hash':private_auth.password_hash('long-example-password',salt)}))
    monkeypatch.setenv('CAREERPILOT_AUTH_FILE',str(auth))
    client=TestClient(w.app)
    assert client.get('/api/workspace').status_code==401
    assert client.get('/workspace').status_code==401
    assert client.get('/api/health').status_code==200
    assert client.get('/api/workspace',auth=('owner','wrong')).status_code==401
    assert client.get('/api/workspace',auth=('owner','long-example-password')).status_code==200
    assert client.get('/api/workspace',headers={'Host':'evil.example'},auth=('owner','long-example-password')).status_code==403
    auth.unlink()
    assert client.get('/api/workspace',auth=('owner','long-example-password')).status_code==401
