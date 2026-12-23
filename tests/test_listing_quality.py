import io
from docx import Document
from fastapi.testclient import TestClient
import workspace as w

H = {'X-CareerPilot': 'local'}


def job(number, location, title='Engineer', description='Python', company='acme'):
    return {'id': str(number), 'source': 'lever', 'company': company, 'title': title, 'location': location, 'description': description, 'url': f'https://example.com/{number}'}


def test_same_opening_in_several_cities_is_shown_once():
    rows = [job(1, 'Pune'), job(2, 'Delhi'), job(3, 'Pune', description='Java'), job(4, 'Pune', company='other'), job(5, 'Mumbai')]
    merged = w.merge_locations(rows)
    assert [j['id'] for j in merged] == ['1', '3', '4']
    assert [x['location'] for x in merged[0]['other_locations']] == ['Delhi', 'Mumbai']


def test_scan_reports_repeats_and_optional_skills(tmp_path, monkeypatch):
    monkeypatch.setattr(w, 'DB', tmp_path / 'repeats.sqlite3')
    import app
    text = 'Python required. Docker is a plus.'
    monkeypatch.setattr(app, 'fetch_board', lambda board: [job(n, city, 'Software Engineer', text) for n, city in enumerate(('Pune', 'Delhi'))])
    client = TestClient(w.app, headers=H)
    client.put('/api/workspace/profile', json={'skills': ['Python'], 'role': 'software engineer', 'boards': ['lever:acme']})
    report = client.post('/api/workspace/scan').json()
    assert (report['matched'], report['eligible_matches'], report['repeated_listings']) == (1, 2, 1)
    saved = client.get('/api/workspace').json()['jobs'][0]
    assert saved['missing'] == ['Docker'] and saved['optional_skills'] == ['Docker'] and len(saved['other_locations']) == 1


def test_resume_draft_bolds_skills_not_everyday_words(tmp_path, monkeypatch):
    monkeypatch.setattr(w, 'DB', tmp_path / 'bold.sqlite3')
    with w.db() as c:
        c.execute('INSERT INTO jobs VALUES(?,?,?,1)', ('1', w.dumps(job(1, 'Pune', description='Golang and Postgres')), w.now()))
    r = TestClient(w.app, headers=H).post('/api/workspace/resume-docx', data={'job_id': '1'}, files={'resume': ('cv.txt', b'Name\nHelped the team go live using Golang and PostgreSQL', 'text/plain')})
    assert r.status_code == 200
    bold = [run.text for p in Document(io.BytesIO(r.content)).paragraphs for run in p.runs if run.bold]
    assert bold == ['Golang', 'PostgreSQL']
