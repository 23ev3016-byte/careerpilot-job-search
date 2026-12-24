"""Experience, seniority and neighbouring internship rules. Examples are written for the tests, not taken from labels."""
import pytest
import workspace as w
from app import rank, title_fit


@pytest.mark.parametrize('text,expected', [
    ('3–6 years in backend engineering', 3), ('4-7 yrs building production systems', 4), ('3 to 5 years of experience', 3),
    ('Experience: 8–10 Years', 8), ('At least 4+ years in product roles', 4), ('5+ years of software quality assurance experience', 5),
    ('1.5-3 years of experience', 1), ('Minimum 3 years sales experience', 3), ('2\xa0years\xa0of experience', 2),
    ('We have grown for over 10 years in India', None), ('In the last 5 years of trading we doubled', None),
    ('Preferred: 5 years experience', None), ('Requires a 4 year degree', None), ('Our company is 12 years old', None),
    ('A 2-year contract', None), ('MBA preferred\n5 years of experience', 5), ('5 years of innovation', None), ('Up to 2 years of experience', None), ('No numbers here', None)])
def test_experience_minimum(text, expected):
    assert w.experience_minimum(text) == expected


@pytest.mark.parametrize('title,expected', [
    ('Software Engineer 2', 'experienced'), ('SDE-III', 'experienced'), ('Data Scientist III', 'experienced'), ('Data Analyst II', 'experienced'),
    ('Software Engineer', 'unknown'), ('Software Engineer I', 'unknown'), ('Software Engineer, 2027 Graduate', 'entry'), ('Software Engineer Intern', 'intern')])
def test_numbered_grades(title, expected):
    assert w.level_hint(title, '') == expected


def order(titles, **settings):
    profile = w.Profile(role='software engineer', skills=['Python'], **settings).model_dump()
    rows = [rank({'id': str(n), 'title': t, 'location': '', 'description': 'Python'}, ['Python'], profile['role'], '', True) for n, t in enumerate(titles)]
    return [j['title'] for j in sorted(filter(None, (w.enrich(r, profile) for r in rows)), key=w.opportunity_order)]


def test_senior_roles_go_last_unless_experience_is_stated():
    titles = ['Senior Software Engineer', 'Software Engineer Intern']
    assert order(titles) == titles[::-1]
    assert order(titles, experience_years=0) == titles[::-1]
    assert not w.enrich({'title': titles[0], 'description': ''}, w.Profile(role='software engineer', experience_years=6).model_dump())['above_level']


@pytest.mark.parametrize('title,role,expected', [
    ('Machine Learning Intern', 'Software Engineer', True), ('Security Research Intern', 'Software Engineer', True),
    ('Machine Learning Engineer', 'Software Engineer', False), ('Security Guard Trainee', 'Software Engineer', False),
    ('Talent Acquisition Intern - IT Recruitment', 'Software Engineer', False), ('Marketing AI Intern', 'Software Engineer', False),
    ('Electrical Intern', 'Data Analyst', False)])
def test_related_internships(title, role, expected):
    ok, score, _ = title_fit(title, role, True)
    assert ok == expected and score == (.5 if expected else 0)
