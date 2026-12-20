from unittest.mock import patch,Mock
from fastapi.testclient import TestClient
import workspace as w
def test_local_rank_grounded(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'rank.sqlite3')
    monkeypatch.setenv('CAREERPILOT_OLLAMA_MODEL','qwen2.5:3b')
    with w.db() as c:
        job={'id':'j','title':'Engineer','description':'Python and SQL','company':'example'}
        c.execute('INSERT INTO jobs(id,data,seen) VALUES(?,?,?)',('j',w.dumps(job),w.now()))
    client=TestClient(w.app,headers={'X-CareerPilot':'local'})
    def rank():
        return client.post('/api/workspace/local-evidence-rank',data={'job_id':'j'},files={'resume':('cv.txt',b'Used Python.\nStudied SQL.\nOther text.','text/plain')}).json()
    with patch('requests.Session.post',return_value=Mock(status_code=200,**{'json.return_value':{'response':'{"indices":[1,0]}'}})) as request:
        assert rank()['items']==['Studied SQL.','Used Python.']
        assert request.call_args.args[0]=='http://127.0.0.1:11434/api/generate'
    with patch('requests.Session.post',return_value=Mock(status_code=200,**{'json.return_value':{'response':'{"indices":[99]}'}})):
        result=rank()
        assert result['mode'].startswith('deterministic fallback')
        assert result['items']==['Used Python.','Studied SQL.']
