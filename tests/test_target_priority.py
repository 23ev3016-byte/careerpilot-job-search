import workspace as w
from fastapi.testclient import TestClient

def test_priority_is_distinct_from_fit():
    p={'skills':['Python','SQL'],'target_skills':['Python','SQL','unconfirmed']}
    a={'id':'a','score':70,'matched':['Python','SQL']}
    b={'id':'b','score':75,'matched':['Python']}
    for row in (a,b):row['target_priority']=w.target_skill_priority(row,p)
    assert a['target_priority']['coverage']==100
    assert b['target_priority']['coverage']==50
    assert sorted([b,a],key=w.opportunity_order)==[a,b]
    assert a['score']==70
    a['review_flags']=['Needs review']
    assert sorted([a,b],key=w.opportunity_order)==[b,a]

def test_target_skills_require_confirmed_profile(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'target.sqlite3')
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    assert c.put('/api/workspace/profile',json={'skills':['Python'],'target_skills':['Invented']}).status_code==422
    assert c.put('/api/workspace/profile',json={'skills':['Python'],'target_skills':['python','Python']}).status_code==200
    assert c.get('/api/workspace').json()['profile']['target_skills']==['Python']
