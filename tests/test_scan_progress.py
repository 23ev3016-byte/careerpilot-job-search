from fastapi.testclient import TestClient
from unittest.mock import patch
import workspace as w
def test_progress(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'scan.sqlite3')
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    c.put('/api/workspace/profile',json={'boards':['greenhouse:a','lever:b']})
    with patch('workspace.search_jobs',return_value={'jobs':[],'fetched':0,'errors':[{'board':'lever:b','error':'not found'}]}):
        assert c.post('/api/workspace/scan',json={}).json()['responding_boards']==['greenhouse:a']
    assert c.get('/api/workspace/scan-progress').json()=={'running':False,'completed':2,'total':2}
