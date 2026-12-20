from unittest.mock import patch
from fastapi import HTTPException
from fastapi.testclient import TestClient
import workspace as w
def test_readiness_is_read_only(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'readiness.sqlite3')
    with w.db() as c:
        for i,status in [('a','Saved'),('b','Approved for application'),('c','Applied'),('d','Saved')]:
            job={'id':i,'title':'Engineer','company':'example','source':'greenhouse','url':'https://example.com/'+i}
            c.execute('INSERT INTO jobs(id,data,seen) VALUES(?,?,?)',(i,w.dumps(job),w.now()))
            c.execute('INSERT INTO applications VALUES(?,?,?,?)',(i,status,'receipt' if i=='c' else '',w.now()))
        c.execute("INSERT INTO email_applications VALUES(?,?,'unknown',?,?)",('d','jobs@example.com',w.now(),None))
    def fresh(i):
        if i=='b':raise HTTPException(409,'Not returned')
        return {'url':'https://example.com/'+i,'description':'Please send your resume to jobs@example.com.'},{}
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    with patch('forms.fresh_job',side_effect=fresh),patch('workspace.google') as google:
        result=c.get('/api/workspace/application-readiness').json()
        items={x['job_id']:x for x in result['items']}
        assert set(items)=={'a','b'}
        assert items['a']['route']=='email instruction found'
        assert items['b']['route']=='unverified'
        assert result['submitted']==0
        google.assert_not_called()
    with w.db() as db:
        assert db.execute("SELECT status FROM applications WHERE job_id='a'").fetchone()[0]=='Saved'
