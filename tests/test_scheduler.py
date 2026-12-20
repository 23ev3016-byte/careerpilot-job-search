from unittest.mock import patch
from fastapi.testclient import TestClient
import workspace as w
def test_scheduler_no_boards_reply_independent(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'schedule.sqlite3')
    monkeypatch.setattr(w,'TOKEN',{'access_token':'fake'})
    with w.db() as db:w.put(db,'profile',w.Profile(scheduled=True).model_dump())
    with patch('workspace.scan') as scan,patch('workspace.check_replies',return_value={'replies':1,'errors':0}) as replies,patch('workspace.followups') as follow:
        w.scheduled_tick();w.scheduled_tick()
        scan.assert_not_called();replies.assert_called_once();follow.assert_called_once()
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    assert c.get('/api/workspace/automation-status').json()['last_scheduled_reply_check']['replies']==1
def test_all_board_failure_does_not_prepare(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'failed.sqlite3')
    with w.db() as db:w.put(db,'profile',w.Profile(boards=['greenhouse:example'],auto_prepare=True).model_dump())
    with patch('workspace.search_jobs',return_value={'jobs':[],'fetched':0,'errors':[{'board':'greenhouse:example','error':'timeout'}]}),patch('workflow.prepare_review') as prepare:
        result=w.scan()
        assert result['status']=='failed'
        assert result['boards_succeeded']==0
        prepare.assert_not_called()
def test_scan_failure_still_checks_replies(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'retry.sqlite3')
    monkeypatch.setattr(w,'TOKEN',{'access_token':'fake'})
    with w.db() as db:w.put(db,'profile',w.Profile(scheduled=True,boards=['greenhouse:example']).model_dump())
    with patch('workspace.scan',side_effect=RuntimeError('test failure')) as scan,patch('workspace.check_replies',return_value={'replies':0,'errors':1}) as replies,patch('workspace.followups') as follow:
        w.scheduled_tick();w.scheduled_tick()
        scan.assert_called_once();replies.assert_called_once();follow.assert_not_called()
