from unittest.mock import patch
import pytest
from io import BytesIO
from docx import Document
from fastapi.testclient import TestClient
import workspace as w
import advanced as a
@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'advanced.sqlite3');w.TOKEN.clear()
    return TestClient(w.app,headers={'X-CareerPilot':'local'})
def seed(client):
    client.put('/api/workspace/profile',json={'name':'Manas','boards':['greenhouse:example'],'skills':['Python'],'evidence':'Built a Python project'})
    j={'id':'greenhouse:example:1','title':'Engineer','company':'example','description':'Python. Please send your resume to jobs@example.com for consideration.','url':'https://example.com/job','location':'India','source':'greenhouse','matched':['Python'],'missing':[],'score':100}
    with patch('workspace.search_jobs',return_value={'jobs':[j],'fetched':1,'errors':[]}):assert client.post('/api/workspace/scan',json={}).status_code==200
    return j
def test_explicit_instructions():
    assert a.candidates('Please send your resume to jobs@example.com.')[0]['email']=='jobs@example.com'
    assert not a.candidates('Questions? contact jobs@example.com')
    assert not a.candidates('Do not send your resume to jobs@example.com')
def test_directory(client):assert len(client.get('/api/workspace/board-directory').json())==8
def test_pack(client):
    j=seed(client);r=client.post('/api/workspace/pack',json={'job_id':j['id']})
    assert r.status_code==200 and 'Built a Python project' in r.json()['text']
def test_email_application(client):
    j=seed(client);d=Document();d.add_paragraph('Manas Python');b=BytesIO();d.save(b)
    form={'job_id':j['id'],'recipient':'jobs@example.com','subject':'Application','body':'Resume attached','confirm':'true'}
    file={'resume':('cv.docx',b.getvalue(),'application/vnd.openxmlformats-officedocument.wordprocessingml.document')}
    with patch('advanced.fetch_board',return_value=[j]),patch('advanced.access',return_value='token'),patch('advanced.google',return_value={'id':'receipt1'}) as g:
        assert client.get('/api/workspace/email-options',params={'job_id':j['id']}).json()['options']
        assert client.post('/api/workspace/apply-email',data=form,files=file).status_code==200
        assert client.post('/api/workspace/apply-email',data=form,files=file).status_code==409
        assert g.call_count==1
    assert client.get('/api/workspace').json()['applications'][0]['receipt'].startswith('Gmail send ID:')
def test_stale_listing(client):
    j=seed(client)
    with patch('advanced.fetch_board',return_value=[]):assert client.get('/api/workspace/email-options',params={'job_id':j['id']}).status_code==409


def test_local_pack_rejects_invented_claims(client):
    from unittest.mock import Mock
    job=seed(client)
    response=Mock(status_code=200, **{'json.return_value':{'response':'{"order":["Invented degree"]}'}})
    with patch('requests.Session.post',return_value=response) as request:
        result=client.post('/api/workspace/pack',json={'job_id':job['id'],'local_ai':True}).json()
    assert result['mode']=='deterministic fallback'
    assert 'Invented degree' not in result['text']
    assert 'Built a Python project' in result['text']
    assert not request.call_args.kwargs['allow_redirects']
