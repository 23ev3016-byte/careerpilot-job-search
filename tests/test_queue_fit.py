from fastapi.testclient import TestClient
import workspace as w
def test_dismiss_preserves_application_history(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'dismiss.sqlite3')
    with w.db() as c:
        w.put(c,'profile',w.Profile(role='Engineer').model_dump())
        for id,status,receipt in [('a','Saved',''),('b','Applied','receipt'),('c','Approved for application','old receipt')]:
            j={'id':id,'title':'Compliance Investigations Associate','company':'example','description':'Python','score':95}
            c.execute('INSERT INTO jobs(id,data,seen) VALUES(?,?,?)',(id,w.dumps(j),w.now()))
            c.execute('INSERT INTO applications VALUES(?,?,?,?)',(id,status,receipt,w.now()))
    client=TestClient(w.app,headers={'X-CareerPilot':'local'})
    assert [x['job_id'] for x in client.get('/api/workspace/queue-fit-review').json()['items']]==['a']
    assert client.post('/api/workspace/dismiss-mismatches',json={'job_ids':['a'],'confirm':False}).status_code==422
    assert client.post('/api/workspace/dismiss-mismatches',json={'job_ids':['a','b'],'confirm':True}).status_code==409
    assert client.post('/api/workspace/dismiss-mismatches',json={'job_ids':['a'],'confirm':True}).json()['dismissed']==1
    with w.db() as c:
        assert dict(c.execute('SELECT job_id,status FROM applications').fetchall())=={'a':'Not a fit','b':'Applied','c':'Approved for application'}
