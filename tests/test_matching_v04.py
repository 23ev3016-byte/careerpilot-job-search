from unittest.mock import patch
from fastapi.testclient import TestClient
import workspace as w
def job(i,title,desc):
    return {'id':str(i),'title':title,'company':'example','location':'India','description':desc,'url':'https://example.com/'+str(i),'source':'greenhouse','score':100,'matched':['Python'],'missing':[]}
def test_experience_and_sparse_evidence():
    p={'level':'entry','min_monthly_inr':0}
    assert w.enrich(job(1,'Senior Graduate Engineer','Python'),p) is None
    assert w.enrich(job(2,'Graduate Engineer','Requires 3+ years of professional experience'),p) is None
    assert w.enrich(job(3,'Graduate Engineer','Python'),p)['score']==55
    assert w.experience_minimum('2–4 years of experience')==2
def test_filter_before_limit_and_preserve_history(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'matching.sqlite3')
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    profile={'name':'Candidate','boards':['greenhouse:example'],'level':'any'}
    c.put('/api/workspace/profile',json=profile)
    senior=job(1,'Senior Engineer','Python')
    with patch('workspace.search_jobs',return_value={'jobs':[senior],'fetched':1,'errors':[]}):
        assert c.post('/api/workspace/scan',json={}).status_code==200
    assert c.post('/api/workspace/application',json={'job_id':'1','status':'Saved'}).status_code==200
    c.put('/api/workspace/profile',json={**profile,'level':'entry'})
    assert not c.get('/api/workspace').json()['latest_job_ids']
    rows=[job(i,'Senior Engineer','Python') for i in range(1,105)]+[job(105,'Graduate Engineer','Python')]
    with patch('workspace.search_jobs',return_value={'jobs':rows,'fetched':105,'errors':[]}) as s:
        assert c.post('/api/workspace/scan',json={}).status_code==200
        assert s.call_args.args[0].limit==8000
    result=c.get('/api/workspace').json()
    assert result['latest_job_ids']==['105']
    assert result['applications'][0]['job_id']=='1'
    assert {'1','105'}<=set(j['id'] for j in result['jobs'])
