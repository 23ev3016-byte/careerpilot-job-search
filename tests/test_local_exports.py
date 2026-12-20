from io import BytesIO
from unittest.mock import patch
from fastapi.testclient import TestClient
from docx import Document
import workspace as w
def test_resume_draft_preserves_source(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'resume.sqlite3')
    with w.db() as c:
        j={'id':'a','title':'Engineer','company':'Example','description':'Python and SQL'}
        c.execute('INSERT INTO jobs(id,data,seen) VALUES(?,?,?)',('a',w.dumps(j),w.now()))
    client=TestClient(w.app,headers={'X-CareerPilot':'local'})
    source=b'Candidate Name\nEducation\nB.Tech\nProjects\nBuilt a Python tool.'
    response=client.post('/api/workspace/resume-docx',data={'job_id':'a'},files={'resume':('cv.txt',source,'text/plain')})
    assert response.status_code==200
    doc=Document(BytesIO(response.content))
    assert [p.text for p in doc.paragraphs]==source.decode().splitlines()
    assert any(run.text=='Python' and run.bold for p in doc.paragraphs for run in p.runs)
    assert 'SQL' not in '\n'.join(p.text for p in doc.paragraphs)
def test_review_cycle_never_sends(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'cycle.sqlite3')
    client=TestClient(w.app,headers={'X-CareerPilot':'local'})
    with patch('workspace.scan',return_value={'boards_succeeded':1}),patch('workflow.prepare_review',return_value={'saved':2,'drafts':1,'sent':0,'submitted':0}) as prepare,patch('workspace.google') as g:
        result=client.post('/api/workspace/run-review-cycle',json={}).json()
        assert result['prepared']['saved']==2
        prepare.assert_called_once()
        g.assert_not_called()
    with patch('workspace.scan',return_value={'boards_succeeded':0}),patch('workflow.prepare_review') as prepare:
        result=client.post('/api/workspace/run-review-cycle',json={}).json()
        assert result['prepared']['submitted']==0
        prepare.assert_not_called()
