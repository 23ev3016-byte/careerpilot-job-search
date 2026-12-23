import pytest
from app import rank
from skills import SKILLS, canonical, optional_skills, skills_in, spans
from workspace import target_skill_priority

# Phrases follow patterns seen in public listings during development.
@pytest.mark.parametrize('text', [
    'own our go-to-market strategy', 'Go-to-Market (GTM) organization', 'plan for go live', 'Go onsite and meet customers',
    'Pay-As-You-Go pricing', 'how big we go.', 'You excel at building teams', 'Excel at balancing priorities', 'Excel across teams',
    'react quickly to change', 'ReAct loops for agents', 'the REACT organization',
])
def test_everyday_words_are_not_skills(text):
    assert not {'Go', 'Excel', 'React'} & set(skills_in(text))


@pytest.mark.parametrize('text,skill', [
    ('services written in Go.', 'Go'), ('Go, Rust or C++', 'Go'), ('Software Engineer (Go/Rust)', 'Go'), ('Golang and gRPC', 'Go'), ('Python or Go-lang', 'Go'),
    ('Microsoft Excel and Google Sheets', 'Excel'), ('Advanced Excel skills', 'Excel'), ('ms excel', 'Excel'),
    ('React Native', 'React'), ('ReactJS', 'React'), ('python, go, excel, react', 'Go'), ('python, go, excel, react', 'Excel'), ('python, go, excel, react', 'React'),
    ('excel', 'Excel'), ('Skills: go', 'Go'), ('K8s clusters', 'Kubernetes'), ('Postgres', 'PostgreSQL'), ('RESTful APIs', 'REST API'),
    ('NodeJS', 'Node.js'), ('Google Cloud', 'GCP'), ('C++ and C#', 'C++'), ('C++ and C#', 'C#'),
])
def test_real_mentions_and_aliases(text, skill):
    assert skill in skills_in(text)


def test_every_canonical_name_is_detected_and_neighbours_are_not():
    assert all(name in skills_in(f'Experience: {name}') for name in SKILLS)
    assert 'SQL' not in skills_in('NoSQL') and 'Java' not in skills_in('JavaScript')


def test_candidate_spelling_matches_without_false_gaps():
    job = {'title': 'Backend Engineer', 'location': 'India', 'description': 'Golang and Postgres. You excel in our go-to-market team.'}
    result = rank(job, ['golang', 'postgres'], '', '')
    assert result['matched'] == ['Go', 'PostgreSQL'] and result['missing'] == [] and result['score'] == 100
    assert canonical(' Unlisted Skill ') == 'unlisted skill'
    assert target_skill_priority(result, {'skills': ['golang'], 'target_skills': ['golang']}) == {'matches': ['Go'], 'coverage': 100}


@pytest.mark.parametrize('text,expected', [
    ('Requirements:   Python and SQL   Nice to have   Docker   Kubernetes   Benefits   Redis Labs perks', ['Docker', 'Kubernetes']),
    ('Preferred Qualifications:\nReact\nMinimum qualifications\nJava', ['React']),
    ('Python required. Docker is a plus. SQL needed.', ['Docker']),
    ('Nice to have: Docker   Linux administration   AWS', ['Docker']),
    ('Python. Preferred qualifications   Python and Redis', ['Redis']),
    ('Desirable Skills, Knowledge and Experience:   Python   Go, Rust', []),
    ('Nice to have:  A clearance. \n \n Experience: \n Linux and AWS', []),
    ('We need Python, SQL and Git.', []),
])
def test_optional_wording(text, expected):
    assert optional_skills('Engineer', text) == expected


def test_title_skill_is_never_optional():
    assert optional_skills('React Developer', 'React is a plus') == []


def test_spans_follow_the_source_text():
    text = 'Go live with Golang, MS Excel'
    assert [(text[a:b], name) for a, b, name in spans(text)] == [('Golang', 'Go'), ('MS Excel', 'Excel')]
