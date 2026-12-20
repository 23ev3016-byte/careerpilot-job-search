from unittest.mock import patch,Mock
from fastapi.testclient import TestClient
import workspace as w
import forms
def test_read_only_checklist(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'forms.sqlite3')
    j={'id':'greenhouse:example:123','company':'example','source':'greenhouse','title':'Engineer','url':'https://example.com/job'}
    with w.db() as c:
        w.put(c,'profile',w.Profile(name='Candidate').model_dump())
        c.execute('INSERT INTO jobs(id,data,seen) VALUES(?,?,?)',(j['id'],w.dumps(j),w.now()))
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    response=Mock(status_code=200)
    response.json.return_value={'id':123,'title':'Engineer','absolute_url':'https://example.com/job','questions':[{'label':'First name','required':True,'fields':[{'name':'first_name','type':'input_text'}]}]}
    with patch('forms.requests.get',return_value=response) as get:
        result=c.get('/api/workspace/form-checklist',params={'job_id':j['id']})
        assert result.status_code==200
        assert result.json()['questions'][0]['required'] is True
        assert get.call_args.kwargs['params']=={'questions':'true'}
    with patch('forms.requests.post') as send:
        result=c.post('/api/workspace/form-preparation',json={'job_id':j['id'],'answers':{'availability':'January'}})
        assert result.json()['answers']=={'full_name':'Candidate','availability':'January'}
        send.assert_not_called()
    assert c.get('/api/workspace').json()['applications']==[]
    assert c.post('/api/workspace/form-preparation',json={'job_id':j['id'],'answers':{'consent':'yes'}}).status_code==422
