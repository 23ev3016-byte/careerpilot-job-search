from fastapi.testclient import TestClient
from unittest.mock import patch, Mock
from app import app, skills_in, rank, fetch_board, safe_url
client=TestClient(app)
def test_health(): assert client.get('/api/health').json()['status']=='ok'
def test_home(): assert 'CareerPilot' in client.get('/').text
def test_resume():
    r=client.post('/api/resume',files={'file':('cv.txt',b'Python and MATLAB, C++','text/plain')}); assert r.status_code==200 and {'Python','MATLAB','C++'}<=set(r.json()['skills'])
def test_empty_resume(): assert client.post('/api/resume',files={'file':('cv.txt',b' ','text/plain')}).status_code==422
def test_bad_extension(): assert client.post('/api/resume',files={'file':('cv.exe',b'Python','application/octet-stream')}).status_code==422
def test_skill_boundary(): assert 'Java' not in skills_in('JavaScript')
def test_rank():
    job={'title':'Python engineer','description':'Python SQL','location':'Bengaluru'}; result=rank(job,['Python'],'engineer','Bengaluru'); assert result['matched']==['Python'] and result['missing']==['SQL'] and result['score']==65
    assert rank(job,['Python'],'engineer','Mumbai') is None
    assert rank(job,['Python'],'accountant','') is None
def test_url(): assert not safe_url('javascript:alert(1)') and safe_url('https://example.com/job')
def test_provider_greenhouse():
    r=Mock(status_code=200); r.json.return_value={'jobs':[{'id':1,'title':'Engineer','location':{'name':'India'},'content':'<p>Python</p>','absolute_url':'https://example.com/job'}]}
    with patch('app.requests.get',return_value=r) as get:
        jobs=fetch_board('greenhouse:example');assert jobs[0]['description']=='Python';assert get.call_args.args[0].startswith('https://boards-api.greenhouse.io/')
def test_provider_lever():
    r=Mock(status_code=200);r.json.return_value=[{'id':'x','text':'Engineer','categories':{'location':'India'},'descriptionPlain':'SQL','applyUrl':'https://example.com/job'}]
    with patch('app.requests.get',return_value=r): assert fetch_board('lever:example')[0]['title']=='Engineer'
def test_search_error():
    with patch('app.fetch_board',side_effect=ValueError('failed')):
        r=client.post('/api/jobs',json={'boards':['greenhouse:example']});assert r.status_code==200 and r.json()['errors'] and not r.json()['jobs']
def test_search_dedup():
    job={'id':'1','company':'test','title':'Engineer','location':'India','description':'Python','url':'https://example.com/job','source':'greenhouse'}
    with patch('app.fetch_board',return_value=[job]):
        r=client.post('/api/jobs',json={'boards':['greenhouse:test','lever:test'],'skills':['Python']});assert r.json()['total_matches']==1
def test_draft():
    r=client.post('/api/draft',json={'name':'Manas','company':'Example','role':'Engineer','skills':['Python']});assert r.status_code==200 and r.json()['sent'] is False and 'Python' in r.json()['body']
def test_docx_resume():
    from docx import Document
    from io import BytesIO
    d=Document();d.add_paragraph('Python and SQL');b=BytesIO();d.save(b)
    r=client.post('/api/resume',files={'file':('cv.docx',b.getvalue(),'application/vnd.openxmlformats-officedocument.wordprocessingml.document')});assert r.status_code==200 and 'SQL' in r.json()['skills']
def test_pdf_resume():
    from io import BytesIO
    from pypdf import PdfWriter
    b=BytesIO();w=PdfWriter();w.add_blank_page(width=200,height=200);w.write(b)
    assert client.post('/api/resume',files={'file':('cv.pdf',b.getvalue(),'application/pdf')}).status_code==422
