from unittest.mock import patch,Mock
from fastapi.testclient import TestClient
import workspace as w
def test_calendar_self_test(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'calendar-test.sqlite3')
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    def provider(method,url,**kwargs):
        if method=='POST':
            event=kwargs['json']
            assert 'attendees' not in event
            assert event['visibility']=='private'
            assert kwargs['params']['sendUpdates']=='none'
            provider.event=event
            return event
        return provider.event
    with patch('workspace.access',return_value='fake'),patch('workspace.google',side_effect=provider) as g,patch('workspace.requests.delete',return_value=Mock(status_code=204)) as delete:
        assert c.post('/api/workspace/google/calendar-self-test',json={'confirm':False}).status_code==422
        g.assert_not_called()
        assert c.post('/api/workspace/google/calendar-self-test',json={'confirm':True}).json()=={'ok':True,'created':True,'read':True,'deleted':True}
        assert g.call_count==2
        assert delete.call_count==1
        assert c.post('/api/workspace/google/calendar-self-test',json={'confirm':True}).status_code==429
    with w.db() as db:assert w.setting(db,'calendar_self_test_pending','')==''
def test_uncertain_calendar_cleanup(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'uncertain.sqlite3')
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    with patch('workspace.access',return_value='fake'),patch('workspace.google',side_effect=Exception('uncertain')),patch('workspace.requests.get',return_value=Mock(status_code=404)):
        assert c.post('/api/workspace/google/calendar-self-test',json={'confirm':True}).status_code==502
        assert c.post('/api/workspace/google/calendar-self-test',json={'confirm':True}).status_code==409
        assert c.post('/api/workspace/google/calendar-test-cleanup',json={'confirm':True}).status_code==200
