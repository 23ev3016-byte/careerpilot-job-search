from unittest.mock import patch
from fastapi.testclient import TestClient
import workspace as w
import workflow
def test_prepare_no_send(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'review.sqlite3')
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    with w.db() as db:
        w.put(db,'profile',w.Profile(name='Candidate').model_dump())
        w.put(db,'latest_job_ids',['a'])
        db.execute('INSERT INTO jobs(id,data,seen) VALUES(?,?,?)',('a',w.dumps({'id':'a','company':'example','title':'Engineer','score':80,'matched':['Python']}),w.now()))
        db.execute('INSERT INTO contacts(email,name,company,source) VALUES(?,?,?,?)',('jobs@example.com','Hiring Team','example','https://example.com'))
    with patch('workspace.google') as g:
        assert c.post('/api/workspace/prepare-review',json={}).json()=={'saved':1,'drafts':1,'sent':0,'submitted':0}
        assert c.post('/api/workspace/prepare-review',json={}).json()=={'saved':0,'drafts':0,'sent':0,'submitted':0}
        g.assert_not_called()
    assert c.get('/api/workspace').json()['outreach'][0]['status']=='draft'
def test_reply_signals():
    assert 'Possible interview request' in workflow.classify_reply('Please share your availability for an interview')['labels']
    assert workflow.classify_reply('Hello')['labels']==['Needs manual review']
def test_restore_approval(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'restore.sqlite3')
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    assert c.post('/api/workspace/google/restore',json={'confirm':False}).status_code==422
    with patch('workspace.config',return_value=('cid','secret')),patch('vault.load_token',return_value={'client_id':'different'}):
        assert c.post('/api/workspace/google/restore',json={'confirm':True}).status_code==409
