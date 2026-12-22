from unittest.mock import patch
from fastapi.testclient import TestClient
import workspace as w

def test_failed_scan_retains_previous_matches_without_preparing(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'scan.sqlite3')
    with w.db() as c:
        w.put(c,'profile',w.Profile(boards=['greenhouse:example'],role='Engineer',auto_prepare=True).model_dump())
        w.put(c,'latest_job_ids',['old'])
        j={'id':'old','title':'Graduate Engineer','company':'example','description':'Python','score':90}
        c.execute('INSERT INTO jobs(id,data,seen) VALUES(?,?,?)',('old',w.dumps(j),w.now()))
    with patch('workspace.search_jobs',return_value={'jobs':[],'fetched':0,'errors':[{'board':'greenhouse:example','error':'timeout'}]}):
        report=w.scan()
    assert report['previous_matches_retained']
    with w.db() as c:
        assert w.setting(c,'latest_job_ids',[])==['old']
        assert w.setting(c,'scan_checkpoint',{})['status']=='failed'
    client=TestClient(w.app,headers={'X-CareerPilot':'local'})
    assert client.post('/api/workspace/prepare-review',json={}).json()['saved']==0
    assert client.post('/api/workspace/shortlist',json={}).json()['added']==0

def test_interrupted_attempt_visible_and_retried(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'recovery.sqlite3')
    with w.db() as c:
        w.put(c,'profile',w.Profile(boards=['greenhouse:example'],scheduled=True).model_dump())
        w.put(c,'scan',{'at':w.now(),'status':'complete'})
        w.put(c,'scan_checkpoint',{'status':'running','completed':0,'total':1})
    client=TestClient(w.app,headers={'X-CareerPilot':'local'})
    assert client.get('/api/workspace/automation-status').json()['scan_checkpoint']['status']=='interrupted'
    with patch('workspace.scan') as scan,patch('workspace.TOKEN',{}):
        w.scheduled_tick()
        scan.assert_called_once()
