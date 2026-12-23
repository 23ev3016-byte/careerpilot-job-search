from fastapi.testclient import TestClient
import workspace as w


def client(tmp_path, monkeypatch):
    monkeypatch.setattr(w, 'DB', tmp_path / 'swipe.sqlite3')
    with w.db() as c:
        w.put(c, 'profile', w.Profile(role='Engineer', skills=['Python'], name='Test').model_dump())
        for i in ('a', 'b'):
            job = {'id': i, 'title': 'Software Engineer', 'company': 'example', 'location': 'India', 'description': 'Python', 'score': 90, 'matched': ['Python'], 'missing': []}
            c.execute('INSERT INTO jobs(id,data,seen) VALUES(?,?,?)', (i, w.dumps(job), w.now()))
        w.put(c, 'latest_job_ids', ['a', 'b'])
    return TestClient(w.app, headers={'X-CareerPilot': 'local'})


def post(c, path, **body):
    return c.post('/api/workspace/' + path, json=body)


def saved(c):
    return [a['job_id'] for a in c.get('/api/workspace').json()['applications']]


def test_skipped_job_is_left_out_of_automatic_saving_until_restored(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    assert post(c, 'skip', job_id='missing').status_code == 404
    for _ in range(2):
        assert post(c, 'skip', job_id='a').status_code == 200
    assert c.get('/api/workspace').json()['skipped_job_ids'] == ['a']
    assert saved(c) == []
    assert post(c, 'shortlist').json()['job_ids'] == ['b']
    assert post(c, 'prepare-review').json()['saved'] == 0
    assert post(c, 'skip', job_id='a', skipped=False).status_code == 200
    assert post(c, 'prepare-review').json()['saved'] == 1


def test_undo_removes_only_an_untouched_save(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    assert post(c, 'application', job_id='a', status='Saved').status_code == 200
    assert post(c, 'unsave', job_id='a').status_code == 200
    assert saved(c) == []
    with w.db() as db:
        assert db.execute('SELECT COUNT(*) FROM transitions').fetchone()[0] == 0
    assert post(c, 'unsave', job_id='a').status_code == 409
    post(c, 'application', job_id='a', status='Saved', notes='Call first')
    post(c, 'application', job_id='b', status='Preparing')
    post(c, 'application', job_id='b', status='Saved', expected_updated=c.get('/api/workspace').json()['applications'][0]['updated'])
    assert post(c, 'unsave', job_id='a').status_code == 409
    assert post(c, 'unsave', job_id='b').status_code == 409
    assert sorted(saved(c)) == ['a', 'b']


def test_undo_keeps_a_save_with_outreach(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch)
    post(c, 'application', job_id='a', status='Saved')
    with w.db() as db:
        db.execute("INSERT INTO contacts VALUES('hr@example.com','HR','example','https://example.com',0)")
        db.execute("INSERT INTO outreach(id,email,job_id,subject,body,kind,status,created) VALUES('o','hr@example.com','a','s','b','introduction','draft',?)", (w.now(),))
    assert post(c, 'unsave', job_id='a').status_code == 409
    assert saved(c) == ['a']
