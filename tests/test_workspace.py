import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch
import workspace as w

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'test.sqlite3')
    w.TOKEN.clear()
    return TestClient(w.app,headers={'X-CareerPilot':'local'})
def seed(client):
    p={'name':'Manas','skills':['Python'],'boards':['greenhouse:example'],'role':'Engineer'}
    assert client.put('/api/workspace/profile',json=p).status_code==200
    job={'id':'greenhouse:example:1','company':'example','title':'Graduate Engineer','location':'India','description':'Python INR 25,000 per month','url':'https://example.com/job','source':'greenhouse','score':100,'matched':['Python'],'missing':[]}
    with patch('workspace.search_jobs',return_value={'jobs':[job],'fetched':1,'errors':[]}):
        assert client.post('/api/workspace/scan',json={}).status_code==200
    return job['id']
def test_workspace(client):assert client.get('/workspace').status_code==200
def test_profile_persistent(client):
    seed(client);r=client.get('/api/workspace').json();assert r['profile']['name']=='Manas' and len(r['jobs'])==1
def test_csrf(client):assert client.put('/api/workspace/profile',headers={'X-CareerPilot':'bad'},json={}).status_code==403
def test_salary():
    assert w.salary_monthly('INR 240,000 per year')['min']==20000
    assert w.salary_monthly('Competitive') is None
def test_filters():
    assert w.enrich({'title':'Engineer','description':'Competitive'},{'min_monthly_inr':20000,'level':'any'}) is None
def test_application_receipt(client):
    i=seed(client)
    assert client.post('/api/workspace/application',json={'job_id':i,'status':'Applied'}).status_code==422
    assert client.post('/api/workspace/application',json={'job_id':i,'status':'Applied','receipt':'manual confirmation'}).status_code==200
def draft(client):
    i=seed(client)
    assert client.post('/api/workspace/contact',json={'email':'hr@example.com','name':'Hiring Team','company':'example','source':'https://example.com/contact'}).status_code==200
    r=client.post('/api/workspace/outreach',json={'email':'hr@example.com','job_id':i});assert r.status_code==200
    return client.get('/api/workspace').json()['outreach'][0]
def test_draft_no_send(client):
    d=draft(client);assert d['status']=='draft'
    assert client.post('/api/workspace/outreach/'+d['id']+'/send',json={'confirm':False}).status_code==422
def test_optout(client):
    d=draft(client);assert client.post('/api/workspace/contact/hr@example.com/optout',json={}).status_code==200
    assert client.get('/api/workspace').json()['outreach'][0]['status']=='cancelled'
def test_revision(client):
    d=draft(client)
    assert client.put('/api/workspace/outreach/'+d['id'],json={'subject':'New subject','body':'New body'}).status_code==200
    with patch('workspace.access',return_value='token'):
        assert client.post('/api/workspace/outreach/'+d['id']+'/send',json={'confirm':True,'revision':d['revision']}).status_code==409
def test_mocked_send_once(client):
    d=draft(client)
    with patch('workspace.access',return_value='token'),patch('workspace.google',side_effect=[{'id':'m1','threadId':'t1'},{'payload':{'headers':[{'name':'Message-ID','value':'<m1@example.com>'}]}}]) as g:
        body={'confirm':True,'revision':d['revision']}
        assert client.post('/api/workspace/outreach/'+d['id']+'/send',json=body).status_code==200
        assert client.post('/api/workspace/outreach/'+d['id']+'/send',json=body).status_code==409
        assert g.call_count==2
def test_uncertain_send_blocks_retry(client):
    d=draft(client)
    with patch('workspace.access',return_value='token'),patch('workspace.google',side_effect=TimeoutError):
        body={'confirm':True,'revision':d['revision']}
        assert client.post('/api/workspace/outreach/'+d['id']+'/send',json=body).status_code==502
        assert client.post('/api/workspace/outreach/'+d['id']+'/send',json=body).status_code==409
def test_mocked_calendar(client):
    from datetime import datetime,timezone,timedelta
    start=datetime.now(timezone.utc)+timedelta(days=1)
    body={'title':'Interview','start':start.isoformat(),'end':(start+timedelta(hours=1)).isoformat(),'confirm':True}
    with patch('workspace.access',return_value='token'),patch('workspace.google',return_value={'id':'event','htmlLink':'https://calendar.google.com/event'}):
        assert client.post('/api/workspace/interview',json=body).status_code==200
def test_no_oauth_without_config(client,monkeypatch):
    monkeypatch.delenv('GOOGLE_CLIENT_ID',raising=False);monkeypatch.delenv('GOOGLE_CLIENT_SECRET',raising=False)
    assert client.post('/api/workspace/google/connect',json={}).status_code==503
def test_clear(client):
    seed(client);assert client.post('/api/workspace/clear',json={'confirm':True}).status_code==200
    assert client.get('/api/workspace').json()['jobs']==[]


def test_application_journal(client):
    job = seed(client)
    def save(stage, **fields):
        return client.post('/api/workspace/application', json=dict(job_id=job,status=stage,**fields))
    def record():
        return client.get('/api/workspace').json()['applications'][0]

    assert save('Preparing', notes='Personal note', deadline='2028-02-30').status_code == 422
    assert save('Preparing', notes='Personal note', deadline='2028-02-29').is_success
    version = record()['updated']
    assert save('Applied', receipt='receipt', expected_updated=version).is_success
    assert save('Saved').status_code == 409
    assert save('Offer', expected_updated=version).status_code == 409
    assert save('Interview').is_success
    row = record()
    assert row['receipt']=='receipt' and row['notes']=='Personal note'
    assert [x['stage'] for x in row['history']]==['Preparing','Applied','Interview']
    assert client.post('/api/workspace/clear',json={'confirm':True}).is_success
    with w.db() as db:
        for table in ['planning','transitions']:
            assert not db.execute('SELECT * FROM '+table).fetchall()


def test_cancel_keeps_snapshot(client):
    job = seed(client)
    def cancel(*args):
        assert w.cancel_scan()['requested']
        return dict(jobs=[], fetched=0, errors=[])
    with patch('workspace.search_jobs',side_effect=cancel):
        assert client.post('/api/workspace/scan',json={}).status_code==409
    assert client.get('/api/workspace').json()['latest_job_ids']==[job]
    assert not w.SCAN_LOCK.locked()
    assert seed(client)==job


def test_macro_upload(client):
    import io, zipfile
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w') as doc:
        doc.writestr('word/vbaProject.bin',b'fixture')
    from app import parse_resume
    with pytest.raises(ValueError,match='Macro'):
        parse_resume(data.getvalue(),'.docx')


def test_snapshot_roundtrip(client,tmp_path,monkeypatch):
    from scripts.snapshot import snapshot
    job=seed(client)
    assert client.post('/api/workspace/application',json={'job_id':job,'status':'Saved','notes':'fixture'}).is_success
    backup=tmp_path/'backup.sqlite3'
    restored=tmp_path/'restored.sqlite3'
    snapshot(w.DB,backup)
    with pytest.raises(FileExistsError):
        snapshot(backup,w.DB)
    snapshot(backup,restored)
    monkeypatch.setattr(w,'DB',restored)
    row=client.get('/api/workspace').json()['applications'][0]
    assert row['notes']=='fixture' and row['history'][0]['stage']=='Saved'


def test_rolling_activity(client):
    job=seed(client)
    for stage in ('Saved','Applied','Interview','Offer'):
        assert client.post('/api/workspace/application',json={
            'job_id':job,'status':stage,'receipt':'fixture' if stage=='Applied' else ''}).is_success
    totals=client.get('/api/workspace/progress').json()['periods']
    assert totals['7']==totals['1']
    assert totals['7']['applied_with_receipt']==totals['7']['offer_stage']==1
    assert totals['1']['outreach_drafts_created']==0


def test_outreach_preflight_never_sends(client):
    d=draft(client)
    with patch('workspace.google') as g:
        result=client.get('/api/workspace/outreach/'+d['id']+'/preflight').json()
        assert not result['ready'] and not result['sent']
        assert 'Connect' in result['message']
        assert result['revision']==d['revision']
        g.assert_not_called()
    client.post('/api/workspace/contact/hr@example.com/optout',json={})
    assert 'opted out' in client.get('/api/workspace/outreach/'+d['id']+'/preflight').json()['message']

def test_missing_receipt_is_uncertain(client):
    d=draft(client)
    with patch('workspace.access',return_value='token'),patch('workspace.google',return_value={}) as g:
        body={'confirm':True,'revision':d['revision']}
        assert client.post('/api/workspace/outreach/'+d['id']+'/send',json=body).status_code==502
        assert client.get('/api/workspace').json()['outreach'][0]['status']=='unknown'
        assert client.post('/api/workspace/outreach/'+d['id']+'/send',json=body).status_code==409
        g.assert_called_once()
