from unittest.mock import patch,Mock
from app import fetch_board
from fastapi.testclient import TestClient
import workspace as w
def test_ashby_public_feed(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'ashby.sqlite3')
    response=Mock(status_code=200)
    item={'title':'Engineering Intern','location':'India','secondaryLocations':[{'location':'Bengaluru'}],'descriptionPlain':'Python','applyUrl':'https://jobs.ashbyhq.com/example/abc/application','isListed':True,'employmentType':'Intern'}
    response.json.return_value={'jobs':[item,{**item,'isListed':False},{**item,'applyUrl':'https://example.com/unsafe'}]}
    with patch('app.requests.get',return_value=response) as get:
        jobs=fetch_board('ashby:example')
        assert len(jobs)==1
        assert jobs[0]['id'].startswith('ashby:example:')
        assert 'Bengaluru' in jobs[0]['location']
        assert jobs[0]['employment_type']=='Intern'
        assert get.call_args.args[0]=='https://api.ashbyhq.com/posting-api/job-board/example'
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    assert c.put('/api/workspace/profile',json={'boards':['ashby:example']}).status_code==200
