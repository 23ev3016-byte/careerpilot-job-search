"""The sentence that says which missing skill matters. It must cite the listing and never touch the score."""
import pytest
import app, demo
import workspace as w
from skills import canonical, explain_fit, skills_in

HAVE = ['Python', 'SQL', 'FastAPI', 'Git', 'Linux', 'Pandas']


def fit(title, text, have=HAVE):
    mine, found = {canonical(s) for s in have}, skills_in(title + ' ' + text)
    return explain_fit(title, text, [s for s in found if s.casefold() in mine], [s for s in found if s.casefold() not in mine])


def gaps(*args):
    return [(g['skill'], g['reason']) for g in fit(*args)['key_gaps']]


def test_six_of_eight_names_the_two_that_matter():
    r = fit('Backend Engineer', 'Must have Kubernetes and AWS. We use Python, FastAPI, SQL, Pandas, Linux and Git.')
    assert (r['have'], r['total']) == (6, 8)
    assert {g['skill'] for g in r['key_gaps']} == {'Kubernetes', 'AWS'}
    assert r['summary'].startswith('You match 6 of 8 skills, but you miss what this job stresses most')


def test_title_comes_before_wording():
    assert gaps('Machine Learning Engineer', 'Docker is required. Python and Machine Learning.') == [
        ('Machine Learning', 'in the job title'), ('Docker', 'marked as required')]


def test_repeated_mentions_count():
    assert gaps('Engineer', 'Python. Build on AWS. Tune AWS. Monitor AWS.') == [('AWS', 'mentioned 3 times')]


@pytest.mark.parametrize('text', [
    'Proficient in at least one language such as Python, Go or Java.',
    'Strong experience in Java, Scala or Python.',
    'Python. Docker is a plus.',
    'Python. Docker is not required.',
    'Required skills: Python, Docker, AWS.',
    'Python. Become an expert in Spark.',
    'Python. Strong knowledge of Communication.',
    'Services in Go and Python.',
])
def test_no_key_gap_without_evidence(text):
    assert gaps('Engineer', text) == []


def test_choice_still_counts_for_someone_with_none_of_them():
    assert {s for s, _ in gaps('Engineer', 'Proficient in Java or Rust.')} == {'Java', 'Rust'}


def test_full_thin_and_empty_listings_are_worded_differently():
    assert fit('Engineer', 'Python and SQL.')['summary'] == 'You have all 2 skills found in this listing.'
    assert 'little to go on' in fit('Engineer', 'Python.')['summary']
    assert fit('Engineer', 'Nice team.')['summary'].startswith('No known skills found')


def test_score_is_unchanged_and_demo_shows_the_gap():
    p = w.Profile(**demo.PROFILE).model_dump()
    seen = {}
    for company, title, location, text, _ in demo.JOBS:
        j = app.rank({'id': company, 'company': company, 'title': title, 'location': location, 'description': text, 'url': 'https://example.com', 'source': 'sample'},
                     p['skills'], p['role'], p['location'], True)
        seen[company] = w.enrich(j, p)
    # Values recorded before the explanation existed.
    assert {k: seen[k + '-sample']['score'] for k in ('orchid', 'monsoon', 'banyan', 'coral')} == {'orchid': 90, 'monsoon': 63, 'banyan': 53, 'coral': 65}
    assert [g['skill'] for g in seen['banyan-sample']['fit']['key_gaps']] == ['Machine Learning']
