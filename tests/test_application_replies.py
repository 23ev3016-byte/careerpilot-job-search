from datetime import datetime,timezone,timedelta
from unittest.mock import patch
import workspace as w
import workflow
def test_application_reply(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'appreply.sqlite3')
    created=(datetime.now(timezone.utc)-timedelta(days=1)).isoformat()
    with w.db() as c:
        c.execute("INSERT INTO email_applications VALUES(?,?,'sent',?,?)",('j','jobs@example.com',created,'sent1'))
        c.execute("INSERT INTO applications VALUES(?,'Applied',?,?)",('j','receipt',created))
    inbound={'id':'reply1','internalDate':str(int(datetime.now(timezone.utc).timestamp()*1000)),'payload':{'headers':[{'name':'From','value':'jobs@example.com'},{'name':'Subject','value':'Application received'}]}}
    with patch('workspace.google',side_effect=[{'threadId':'t1'},{'messages':[inbound]}]):
        assert workflow.check_application_replies()=={'replies':1,'errors':0}
    with w.db() as c:
        assert c.execute('SELECT status FROM applications').fetchone()[0]=='Recruiter replied'
    with patch('workspace.google') as g:
        assert workflow.check_application_replies()=={'replies':0,'errors':0}
        g.assert_not_called()
