import base64
from email import policy
from email.parser import BytesParser
from unittest.mock import patch
from fastapi.testclient import TestClient
import workspace as w

def test_self_test_confirmation_and_recipient(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'selftest.sqlite3')
    monkeypatch.setattr(w,'TOKEN',{'account':'owner@example.com','access_token':'mock'})
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    with patch('workspace.access',return_value='mock'),patch('workspace.google',return_value={'id':'m1'}) as g:
        assert c.post('/api/workspace/google/self-test',json={'confirm':False}).status_code==422
        g.assert_not_called()
        result=c.post('/api/workspace/google/self-test',json={'confirm':True,'recipient':'other@example.com'})
        assert result.status_code==200
        raw=g.call_args.kwargs['json']['raw']
        message=BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(raw))
        assert str(message['To'])=='owner@example.com'
        assert c.post('/api/workspace/google/self-test',json={'confirm':True}).status_code==429
        assert g.call_count==1
