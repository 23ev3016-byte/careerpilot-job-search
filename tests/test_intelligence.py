from fastapi.testclient import TestClient
import workspace as w
from unittest.mock import patch
def test_evidence_and_outcomes(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'evidence.sqlite3')
    j={'id':'j','title':'Engineer','company':'example','description':'Python and SQL','score':80,'graduation_hint':{'status':'mentioned'}}
    with w.db() as c:
        w.put(c,'latest_job_ids',['j'])
        c.execute('INSERT INTO jobs(id,data,seen) VALUES(?,?,?)',('j',w.dumps(j),w.now()))
    client=TestClient(w.app,headers={'X-CareerPilot':'local'})
    with patch('workspace.google') as g:
        result=client.post('/api/workspace/resume-evidence',data={'job_id':'j'},files={'resume':('cv.txt',b'Built a Python tool.','text/plain')})
        assert result.status_code==200
        assert result.json()['evidence']==[{'skill':'Python','quotes':['Built a Python tool.']}]
        assert result.json()['missing']==['SQL']
        assert result.json()['coverage']==50
        assert client.get('/api/workspace/decision-brief').json()['items'][0]['action']=='Prepare application for review'
        assert client.get('/api/workspace/outcome-metrics').json()['email_applications']['reply_rate'] is None
        g.assert_not_called()
    with w.db() as c:
        c.execute("INSERT INTO email_applications VALUES(?,?,'replied',?,?)",('j','jobs@example.com',w.now(),'provider-id'))
    assert client.get('/api/workspace/decision-brief').json()['items'][0]['action']=='Track existing application'
    assert client.get('/api/workspace/outcome-metrics').json()['email_applications']['reply_rate']==100
