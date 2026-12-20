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
