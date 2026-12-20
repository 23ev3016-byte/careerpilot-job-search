from app import rank,title_fit,location_fit
from fastapi.testclient import TestClient
import workspace as w
def test_technical_title_matching():
    assert not title_fit('Compliance Investigations Associate','Associate',True)[0]
    assert not title_fit('Compliance International Investigations Associate','',True)[0]
    assert not title_fit('Financial Analyst','Data Analyst',True)[0]
    assert title_fit('Embedded Firmware Engineer','Electrical Engineer, Embedded Systems',True)[0]
    assert title_fit('Software Engineer Intern','Software Developer',True)[0]
    assert title_fit('Graduate Engineer','Engineer',True)[0]
    assert title_fit('Compliance Investigations Associate','Compliance',False)[0]
    assert location_fit('Bengaluru, Karnataka','Bangalore')
    assert location_fit('Hyderabad','India')
    assert not location_fit('Remote - United States','India')
    assert rank({'title':'Compliance Investigations Associate','description':'Python SQL','location':'India'},['Python','SQL'],'Associate','India',True) is None
def test_historical_review_gate(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'fit.sqlite3')
    p=w.Profile(role='Engineer',technical_only=True).model_dump()
    assert w.fit_warnings({'title':'Compliance Investigations Associate','description':'Python'},p)
    assert not w.fit_warnings({'title':'Graduate Engineer','description':'Python'},p)
    with w.db() as c:
        w.put(c,'profile',p);w.put(c,'latest_job_ids',['old'])
        job={'id':'old','title':'Compliance Investigations Associate','company':'example','score':95,'description':'Python'}
        c.execute('INSERT INTO jobs(id,data,seen) VALUES(?,?,?)',('old',w.dumps(job),w.now()))
    client=TestClient(w.app,headers={'X-CareerPilot':'local'})
    assert client.post('/api/workspace/shortlist',json={}).json()['added']==0
    assert client.put('/api/workspace/profile',json={**p,'scheduled':True}).status_code==200
    with w.db() as c:assert w.setting(c,'latest_job_ids',[])==['old']
