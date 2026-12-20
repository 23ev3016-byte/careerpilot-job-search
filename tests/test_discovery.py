from unittest.mock import patch
from fastapi.testclient import TestClient
import workspace as w
import discovery as d
def test_expanded_seeds():
    rows=d.expanded_boards()
    assert 100<=len(rows)<=120
    assert len({r['board'] for r in rows})==len(rows)
    assert all('unverified' in r['status'] for r in rows)
def test_candidate_filters():
    j={'title':'Graduate Engineer','description':'Python, 2 years of experience. Class of 2027','matched':['Python'],'missing':[],'score':100}
    p={'level':'early','min_monthly_inr':0,'experience_years':0,'graduation_year':2027,'minimum_match':40}
    assert w.enrich(j,p) is None
    p['experience_years']=2
    assert w.enrich(j,p)['score']==55
    p['minimum_match']=60
    assert w.enrich(j,p) is None
    assert d.graduation_hint('Class of 2026',2027)['status']=='review'
def test_shortlist_does_not_submit(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'queue.sqlite3')
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    with w.db() as conn:
        w.put(conn,'latest_job_ids',['a','b'])
        for id,score in [('a',80),('b',0),('old',95)]:
            conn.execute('INSERT INTO jobs(id,data,seen) VALUES(?,?,?)',(id,w.dumps({'id':id,'score':score}),w.now()))
    assert c.post('/api/workspace/shortlist',json={}).json()=={'added':1,'job_ids':['a'],'submitted':0}
    assert c.post('/api/workspace/shortlist',json={}).json()['added']==0
    assert c.get('/api/workspace').json()['applications'][0]['status']=='Saved'
def test_official_contact_discovery():
    j={'company':'example','url':'https://example.com/job','description':'For hiring questions contact careers@example.com. Other address john@example.com.'}
    with patch('discovery.fresh_job',return_value=(j,{})):
        assert [r['email'] for r in d.hiring_contacts('id')['contacts']]==['careers@example.com']
    j['description']='For disability accommodations contact careers@example.com.'
    with patch('discovery.fresh_job',return_value=(j,{})):
        assert d.hiring_contacts('id')['contacts']==[]
def test_batch_scan(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'batch.sqlite3')
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    assert c.put('/api/workspace/profile',json={'boards':['greenhouse:board'+str(i) for i in range(17)]}).status_code==200
    with patch('workspace.search_jobs',return_value={'jobs':[],'fetched':0,'errors':[]}) as mock:
        assert c.post('/api/workspace/scan',json={}).json()['boards_succeeded']==17
        assert [len(x.args[0].boards) for x in mock.call_args_list]==[8,8,1]
