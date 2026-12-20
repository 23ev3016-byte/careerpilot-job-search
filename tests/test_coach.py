from fastapi.testclient import TestClient
from unittest.mock import patch
import workspace as w
def test_coach_and_actions(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'coach.sqlite3')
    with w.db() as c:
        w.put(c,'profile',w.Profile(name='Candidate',skills=['Python'],boards=['greenhouse:example']).model_dump())
        job={'id':'j','title':'Engineer','company':'example','matched':['Python','Java'],'missing':['SQL']}
        c.execute('INSERT INTO jobs(id,data,seen) VALUES(?,?,?)',('j',w.dumps(job),w.now()))
        c.execute("INSERT INTO applications VALUES(?,'Saved','',?)",('j',w.now()))
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    with patch('workspace.google') as g:
        result=c.post('/api/workspace/interview-prep',json={'job_id':'j'}).json()
        assert result['matched_skills']==['Python']
        assert result['study_topics']==['SQL']
        assert any('Python' in q['question'] for q in result['questions'])
        assert any(i['tab']=='applications' and i['count']==1 for i in c.get('/api/workspace/action-center').json()['items'])
        g.assert_not_called()
