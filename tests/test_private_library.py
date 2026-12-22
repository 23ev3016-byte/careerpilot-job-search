from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from cryptography.fernet import Fernet
import workspace as w

def test_private_library(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'library.sqlite3')
    key=tmp_path/'library.key'
    key.write_bytes(Fernet.generate_key())
    monkeypatch.setenv('CAREERPILOT_LIBRARY_KEY_FILE',str(key))
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    files={'resume':('resume.txt',b'Private example text Python','text/plain')}
    path='/api/workspace/private-library'
    assert c.post(path+'/resume',data={'label':'v2','confirm':'false'},files=files).status_code==422
    response=c.post(path+'/resume',data={'label':'v2','days':'7','confirm':'true'},files=files)
    assert response.status_code==200,response.text
    identifier=response.json()['id']
    assert b'Private example text' not in w.DB.read_bytes()
    assert c.get(path).json()['items'][0]['label']=='v2'
    assert c.get(path+'/'+identifier+'/download').text=='Private example text Python'
    practice=c.post(path+'/practice',json={'label':'test','sections':[True,False,True,False],'confirm':True,'days':30})
    assert practice.status_code==200
    with w.db() as db:db.execute('UPDATE private_library SET expires=? WHERE id=?',((datetime.now(timezone.utc)-timedelta(days=1)).isoformat(),identifier))
    assert c.get(path+'/'+identifier+'/download').status_code==404
    monkeypatch.delenv('CAREERPILOT_LIBRARY_KEY_FILE')
    assert not c.get(path).json()['available']
    assert c.delete(path+'/'+practice.json()['id']).status_code==200
    assert not c.get(path).json()['items']
