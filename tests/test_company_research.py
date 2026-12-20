from unittest.mock import patch
import workspace as w
from fastapi.testclient import TestClient
def test_company_research(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'research.sqlite3')
    with w.db() as c:
        j={'id':'greenhouse:example:1','title':'Graduate Engineer','company':'example','source':'greenhouse','score':80,'description':'Python'}
        w.put(c,'latest_job_ids',[j['id']])
        c.execute('INSERT INTO jobs(id,data,seen) VALUES(?,?,?)',(j['id'],w.dumps(j),w.now()))
    public=[{'id':'other','title':'Other role','company':'example','url':'https://example.com/jobs','description':'For general hiring inquiries contact careers@example.com.'},
        {'id':'other2','title':'Sales','company':'example','url':'https://example.com/sales','description':'Send your application to jobs@example.com.'}]
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    with patch('app.fetch_board',return_value=public),patch('workspace.google') as g:
        result=c.get('/api/workspace/company-contact-research').json()
        assert [x['email'] for x in result['contacts']]==['careers@example.com']
        assert result['companies'][0]['board']=='greenhouse:example'
        assert not c.get('/api/workspace').json()['contacts']
        g.assert_not_called()
