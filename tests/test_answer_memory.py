import pytest
from fastapi.testclient import TestClient
from cryptography.fernet import Fernet
import workspace as w

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'answer-test.sqlite3')
    key=tmp_path/'library.key'
    key.write_bytes(Fernet.generate_key())
    monkeypatch.setenv('CAREERPILOT_LIBRARY_KEY_FILE',str(key))
    return TestClient(w.app,headers={'X-CareerPilot':'local'})

def test_answer_memory_is_explicit_and_encrypted(client):
    path='/api/workspace/answer-memory'
    facts={'availability':'Fixture availability','experience':'Fixture experience'}
    assert client.put(path,json={'answers':facts}).status_code==422
    assert client.put(path,json={'answers':{'email':'fixture@example.test'},'confirm':True}).status_code==422
    assert client.put(path,json={'answers':facts,'days':7,'confirm':True}).status_code==200
    assert client.get(path).json()['answers']==facts
    with w.db() as c:
        raw=c.execute("SELECT payload FROM private_library WHERE kind='answers'").fetchone()[0]
        assert b'Fixture experience' not in raw
    assert client.get('/api/workspace/private-library').json()['items']==[]
    assert client.delete(path).status_code==200
    assert client.get(path).json()['answers']=={}

def test_answer_memory_expiry_and_clear(client):
    path='/api/workspace/answer-memory'
    payload={'answers':{'education':'Fixture degree'},'confirm':True}
    assert client.put(path,json=payload).is_success
    with w.db() as c:c.execute("UPDATE private_library SET expires='2000-01-01T00:00:00+00:00' WHERE kind='answers'")
    assert client.get(path).json()['answers']=={}
    assert client.put(path,json=payload).is_success
    assert client.post('/api/workspace/clear',json={'confirm':True}).is_success
    assert client.get(path).json()['answers']=={}
