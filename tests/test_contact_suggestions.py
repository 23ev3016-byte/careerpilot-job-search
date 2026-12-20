from fastapi.testclient import TestClient
from unittest.mock import patch
import workspace as w
def test_suggestions_review_only(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'contacts.sqlite3')
    with w.db() as c:
        w.put(c,'latest_job_ids',['a','b'])
        for i,score in [('a',80),('b',0),('old',95)]:
            j={'id':i,'title':'Engineer','company':i,'url':'https://example.com/'+i,'description':'For recruitment queries contact careers@'+i+'.example','score':score}
            c.execute('INSERT INTO jobs(id,data,seen) VALUES(?,?,?)',(i,w.dumps(j),w.now()))
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    with patch('workspace.google') as g:
        r=c.get('/api/workspace/contact-suggestions').json()
        assert [x['email'] for x in r['contacts']]==['careers@a.example']
        assert c.get('/api/workspace').json()['contacts']==[]
        g.assert_not_called()
