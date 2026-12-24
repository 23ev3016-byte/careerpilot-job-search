"""Google Jobs source. Every provider answer here is invented; no search is made."""
import json
import pytest
from fastapi.testclient import TestClient
import google_jobs as g
import workspace as w

H = {'X-CareerPilot': 'local'}
SECRET = 'a' * 64
ROW = {'title': 'Software Engineer Intern', 'company_name': 'Orchid Labs', 'location': 'Hubballi, Karnataka', 'description': 'Python and SQL internship',
       'detected_extensions': {'posted_at': '2 days ago', 'schedule_type': 'Internship', 'salary': '₹15K–₹30K a month'},
       'apply_options': [{'title': 'LinkedIn', 'link': 'https://www.linkedin.com/jobs/view/1?utm_source=google&x=1'}, {'title': 'Orchid', 'link': 'https://careers.orchidlabs.com/1'}]}


class Answer:
    def __init__(self, data, code=200): self.data, self.status_code = data, code
    def json(self): return self.data


@pytest.fixture
def client(tmp_path, monkeypatch):
    path = tmp_path / 'serpapi.txt'
    path.write_text(SECRET + '\n')
    monkeypatch.setenv('CAREERPILOT_SERPAPI_KEY_FILE', str(path))
    monkeypatch.setattr(w, 'DB', tmp_path / 'data' / 'g.sqlite3')
    state = {'left': 200, 'asked': [], 'rows': [ROW], 'code': 200}

    def get(url, params=None, **_):
        assert url.startswith('https://serpapi.com/') and params['api_key'] == SECRET
        if url.endswith('account.json'): return Answer({'total_searches_left': state['left']})
        state['asked'].append(params)
        return Answer({'jobs_results': state['rows']} if state['code'] == 200 else {'error': 'x'}, state['code'])
    monkeypatch.setattr(g.requests, 'get', get)
    c = TestClient(w.app, headers=H)
    c.state = state
    return c


PROFILE = {'skills': ['Python', 'SQL'], 'role': 'Software Engineer', 'location': 'India', 'level': 'early', 'experience_years': 0, 'google_jobs': True}


def test_scan_works_without_boards_and_uses_the_cache(client):
    assert client.put('/api/workspace/profile', json=PROFILE).status_code == 200
    report = client.post('/api/workspace/scan').json()
    assert report['status'] == 'complete' and report['google_jobs']['searches'] == 2 and report['matched'] == 1
    assert [p['q'] for p in client.state['asked']] == ['software engineer intern', 'software engineer fresher']
    job = client.get('/api/workspace').json()['jobs'][0]
    assert job['location'] == 'Hubballi, Karnataka, India' and job['level_hint'] == 'intern'
    assert job['url'] == 'https://careers.orchidlabs.com/1' and job['link_kind'] == 'employer'
    assert job['apply_links'][1]['url'] == 'https://www.linkedin.com/jobs/view/1?x=1'
    assert job['salary']['min'] == 15000 and job['salary']['max'] == 30000
    again = client.post('/api/workspace/scan').json()['google_jobs']
    assert again['searches'] == 0 and again['cached'] == 2 and len(client.state['asked']) == 2


def test_nothing_is_sent_until_the_user_turns_it_on(client):
    client.put('/api/workspace/profile', json=PROFILE | {'google_jobs': False})
    assert client.post('/api/workspace/scan').status_code == 422 and not client.state['asked']


def test_only_role_level_and_place_are_sent(client):
    client.put('/api/workspace/profile', json=PROFILE | {'name': 'Private Person', 'evidence': 'secret project'})
    client.post('/api/workspace/scan')
    sent = json.dumps(client.state['asked'])
    assert 'Private' not in sent and 'secret' not in sent and 'SQL' not in sent


def test_failed_search_keeps_the_key_out_and_reports_failure(client):
    client.state['code'] = 500
    client.put('/api/workspace/profile', json=PROFILE)
    r = client.post('/api/workspace/scan')
    assert r.json()['status'] == 'failed' and SECRET not in r.text and SECRET not in client.get('/api/workspace').text


def test_monthly_reserve_and_daily_limit(client):
    client.state['left'] = g.KEEP_LEFT
    jobs, report = g.search(PROFILE)
    assert not jobs and not client.state['asked'] and 'monthly' in report['note']
    client.state['left'] = 200
    for n in range(8):
        g.search(PROFILE | {'role': f'role {n}', 'level': 'intern'})
    assert len(client.state['asked']) == g.PER_ACCOUNT_DAY
    assert "Today's" in g.search(PROFILE | {'role': 'another'})[1]['note']


def test_no_key_or_demo_means_off(client, monkeypatch):
    monkeypatch.setenv('CAREERPILOT_DEMO', '1')
    assert not g.enabled()
    monkeypatch.delenv('CAREERPILOT_DEMO')
    monkeypatch.delenv('CAREERPILOT_SERPAPI_KEY_FILE')
    assert not g.enabled() and not client.get('/api/workspace').json()['google_jobs_ready']


@pytest.mark.parametrize('url,company,kind', [
    ('https://jobs.lever.co/x/1', 'Anything', 'employer'), ('https://careers.thalesgroup.com/1', 'Thales', 'employer'),
    ('https://in.linkedin.com/jobs/1', 'Thales', 'portal'), ('https://jobs.example.co.in/1', 'Example Technologies', 'employer'),
    ('https://notlinkedin.com/1', 'Thales', 'other'), ('https://linkedin.com.evil.net/1', 'Thales', 'other'), ('https://technologies.com/1', 'Nova Technologies', 'other')])
def test_link_kind(url, company, kind):
    assert g.link_kind(url, company) == kind


@pytest.mark.parametrize('value,expected', [('₹10K a month', '₹10,000 per month'), ('₹3L–₹4.5L a year', '₹300,000 - ₹450,000 per year'), ('$5 an hour', ''), (None, '')])
def test_salary(value, expected):
    assert g.salary_text(value).endswith(expected) and bool(g.salary_text(value)) == bool(expected)


def test_unsafe_links_and_incomplete_rows_are_dropped():
    assert g.convert(ROW | {'apply_options': [{'title': 'x', 'link': 'javascript:alert(1)'}, {'title': 'y', 'link': 'http://plain.example'}]}) is None
    assert g.convert({}) is None


def test_listing_is_handed_over_not_rechecked(client):
    client.put('/api/workspace/profile', json=PROFILE)
    client.post('/api/workspace/scan')
    identifier = client.get('/api/workspace').json()['jobs'][0]['id']
    assert client.get('/api/workspace/form-checklist', params={'job_id': identifier}).json()['mode'] == 'listing handoff'
    client.post('/api/workspace/application', json={'job_id': identifier, 'status': 'Saved'})
    item = client.get('/api/workspace/application-readiness').json()['items'][0]
    assert item['route'] == 'open the listing' and item['url']


@pytest.mark.parametrize('text,expected', [
    ('Candidates must pay a registration fee', True), ('A refundable deposit is collected', True), ('Training fees: 5000', True),
    ('There is no registration fee', False), ("We do not charge any training fee", False), ('We process training data', False)])
def test_payment_language(text, expected):
    assert w.payment_language(text) == expected


def test_plural_level_words_in_titles():
    assert w.level_hint('Face-to-Face For Data Analyst (Freshers)', '') == 'entry' and w.level_hint('Interns - Software', '') == 'intern'


def test_a_failed_search_is_marked(client):
    client.state['code'] = 500
    assert g.search(PROFILE)[1]['failed'] is True
