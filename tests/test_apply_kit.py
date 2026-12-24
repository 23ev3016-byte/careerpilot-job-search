"""Eligibility notes and the resume steps of Prepare & apply."""
import io
import pytest
from docx import Document
from fastapi.testclient import TestClient
import app
import workspace as w

H = {'X-CareerPilot': 'local'}


def seen(title, text='', **settings):
    p = w.Profile(**({'role': 'Software Engineer', 'skills': ['Python'], 'level': 'early', 'experience_years': 0} | settings)).model_dump()
    job = app.rank({'id': title, 'title': title, 'description': text, 'location': 'India', 'company': 'x'}, p['skills'], p['role'], '', True)
    return job and w.enrich(job, p)


def test_one_more_year_is_shown_with_a_note_and_listed_lower():
    near, plain = seen('Junior Software Engineer', 'Python. 1+ years of experience'), seen('Associate Software Engineer', 'Java and Go')
    assert 'mentions 1 year of experience; your profile says 0' in near['eligibility_checks'][0] and plain['eligibility_checks'] == []
    assert sorted([near, plain], key=w.opportunity_order)[0] is plain
    assert seen('Junior Software Engineer', '2+ years of experience') is None
    assert 'Explicit experience exceeds preference' in w.fit_warnings(near, w.Profile(role='Software Engineer', experience_years=0).model_dump())


def test_a_title_for_freshers_is_not_hidden_by_a_number():
    assert seen('Software Developer (Freshers can apply)', '5 years of experience')['eligibility_checks']
    assert seen('Senior Software Developer (Freshers can apply)', '5 years of experience') is None


@pytest.mark.parametrize('title,shown', [
    ('HCLTech Graduate Engineer Trainee Program', True), ('Rockwell Off-Campus Drive: Graduate Trainee Engineer', True),
    ('Graduate Engineer Trainee - Mechanical', False), ('Graduate Engineer Trainee, Electrical', False), ('Graduate Trainee Sales Engineer', False), ('Trainee', False)])
def test_general_graduate_programmes(title, shown):
    job = seen(title, 'Python')
    assert bool(job) == shown
    if shown:
        assert 'does not name your field' in job['eligibility_checks'][0]
        assert app.PROGRAMME_REASON in w.fit_warnings(job, w.Profile(role='Software Engineer').model_dump())


@pytest.fixture
def client(tmp_path, monkeypatch):
    from cryptography.fernet import Fernet
    key = tmp_path / 'library.key'
    key.write_bytes(Fernet.generate_key())
    monkeypatch.setenv('CAREERPILOT_LIBRARY_KEY_FILE', str(key))
    monkeypatch.setattr(w, 'DB', tmp_path / 'k.sqlite3')
    with w.db() as c:
        c.execute('INSERT INTO jobs VALUES(?,?,?,1)', ('j', w.dumps({'id': 'j', 'title': 'Engineer', 'company': 'acme', 'description': 'Python, SQL and Docker'}), w.now()))
    return TestClient(w.app, headers=H)


CV = b'Asha\nasha@example.com\nSkills\nPython, SQL, C++\nProjects\nBuilt a Python tool'


def lines(response):
    assert response.status_code == 200, response.text
    return [p.text for p in Document(io.BytesIO(response.content)).paragraphs]


def test_draft_from_a_saved_resume_adds_only_skills_already_in_it(client):
    saved = client.post('/api/workspace/private-library/resume', data={'label': 'main', 'confirm': 'true', 'days': '7'}, files={'resume': ('cv.txt', CV)}).json()['id']
    text = lines(client.post('/api/workspace/resume-docx', data={'job_id': 'j', 'library_id': saved, 'skills_line': 'true'}))
    assert text[2].startswith('Skills relevant to this role: ') and text[3] == 'Skills'
    assert 'Python' in text[2] and 'SQL' in text[2] and 'Docker' not in ' '.join(text) and 'C++' not in text[2]
    assert [x for i, x in enumerate(text) if i != 2] == CV.decode().split('\n')
    report = client.post('/api/workspace/resume-evidence', data={'job_id': 'j', 'library_id': saved}).json()
    assert report['missing'] == ['Docker']


def test_draft_is_unchanged_without_the_option_and_needs_a_resume(client):
    assert lines(client.post('/api/workspace/resume-docx', data={'job_id': 'j'}, files={'resume': ('cv.txt', CV)})) == CV.decode().split('\n')
    assert client.post('/api/workspace/resume-docx', data={'job_id': 'j'}).status_code == 422
    assert client.post('/api/workspace/resume-docx', data={'job_id': 'j', 'library_id': 'missing'}).status_code == 404


def test_cover_note_uses_only_saved_facts(client):
    with w.db() as c:
        job = w.loads(c.execute("SELECT data FROM jobs WHERE id='j'").fetchone()[0]) | {'matched': ['Python', 'Docker'], 'missing': ['SQL']}
        c.execute("UPDATE jobs SET data=? WHERE id='j'", (w.dumps(job),))
    client.put('/api/workspace/profile', json={'name': 'Asha', 'skills': ['Python'], 'evidence': 'Built a Python tool.'})
    text = client.get('/api/workspace/cover-note', params={'job_id': 'j'}).json()['text']
    assert 'Engineer role at acme' in text and 'match the listing: Python.' in text and 'Built a Python tool.' in text and text.endswith('Asha')
    assert 'Docker' not in text and 'SQL' not in text
