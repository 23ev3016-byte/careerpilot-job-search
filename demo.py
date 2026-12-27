"""Public demo: a temporary workspace of invented records for each visitor."""
import os, threading, time
from collections import deque
from datetime import datetime, timedelta, timezone

MAX_WORKSPACES = 40
LIFETIME = 2 * 3600
IDLE = 600
CREATED_PER_MINUTE = 20
MAX_DB_BYTES = 10 * 1024 * 1024
REQUESTS_PER_MINUTE = 150
# Small public boards only: the free host has little memory.
BOARDS = ('greenhouse:cloudsek', 'greenhouse:enterpret', 'lever:fampay', 'lever:merklescience', 'ashby:linear', 'ashby:supabase')
BLOCKED = ('/account', '/api/account', '/api/admin', '/api/workspace/google', '/api/workspace/apply-email')
_created, _lock = deque(), threading.Lock()


def enabled():
    return os.environ.get('CAREERPILOT_DEMO') == '1'


def too_fast():
    now = time.monotonic()
    with _lock:
        while _created and now - _created[0] > 60:
            _created.popleft()
        if len(_created) >= CREATED_PER_MINUTE:
            return True
        _created.append(now)
        return False


PROFILE = {
    'name': 'Demo Candidate', 'role': 'Software Engineer, Data Analyst, Embedded Engineer', 'location': 'India',
    'skills': ['Python', 'SQL', 'FastAPI', 'Git', 'Linux', 'Embedded Systems', 'C++', 'Pandas'],
    'evidence': 'Built a FastAPI service with Python and SQL for a college project (sample text).',
    'boards': list(BOARDS[:4]), 'graduation_year': 2027, 'level': 'any',
}
JOBS = (
    ('orchid-sample', 'Graduate Software Engineer', 'Bengaluru, India', 'Entry level role building REST APIs in Python and FastAPI with SQL. Git and Linux required. Docker is a plus. INR 60,000 per month.', 'Interview'),
    ('neem-sample', 'Backend Software Engineer', 'Gurugram, India', 'Must have Kubernetes and AWS in production. Services in Python and FastAPI with SQL and Pandas, on Linux, with Git.', None),
    ('kestrel-sample', 'Data Analyst Intern', 'Pune, India', 'Internship working with Python, Pandas and SQL. Tableau is useful. Stipend INR 25,000 per month.', 'Applied'),
    ('tamarind-sample', 'Embedded Software Engineer', 'Hyderabad, India', 'Develop firmware in C++ for Embedded Systems on Linux. Knowledge of FPGA is a plus. Graduates of 2027 may apply.', 'Ready for review'),
    ('monsoon-sample', 'Junior Backend Engineer', 'Remote, India', 'Services written in Go and PostgreSQL, deployed on Kubernetes. Python and Git also used.', 'Saved'),
    ('lantern-sample', 'Associate Data Engineer', 'Chennai, India', 'Pipelines in Python, SQL and Spark on AWS. Pandas and Git expected.', None),
    ('banyan-sample', 'Machine Learning Engineer Trainee', 'Gurugram, India', 'Python, PyTorch and Machine Learning. SQL and Docker helpful.', None),
    ('coral-sample', 'Senior Software Engineer', 'Mumbai, India', 'Requires 6 years of experience with Python, SQL and AWS.', None),
    ('saffron-sample', 'Software Developer', 'Noida, India', 'Python developer. Candidates must pay a registration fee before the interview.', None),
    ('jasmine-sample', 'Python Developer Intern', 'Remote, India', 'Internship building FastAPI services with Python and Git. Stipend INR 20,000 per month.', None),
    ('peepal-sample', 'Junior Data Analyst', 'Bengaluru, India', 'Entry level role using SQL, Python and Power BI for reporting.', None),
    ('indigo-sample', 'Embedded Engineer Trainee', 'Coimbatore, India', 'C++ and Embedded Systems on Linux. Python for test scripts. CAN bus knowledge is a plus.', None),
)


def seed(w):
    """Write sample records using the same ranking code as a real scan."""
    from app import rank
    now = datetime.now(timezone.utc)
    ago = lambda days: (now - timedelta(days=days)).isoformat()
    profile = w.Profile(**PROFILE).model_dump()
    jobs = []
    for number, (company, title, location, description, _) in enumerate(JOBS):
        job = {'id': f'sample:{company}:{number}', 'company': company, 'title': title, 'location': location,
               'description': description + ' Invented listing for this demo.', 'url': f'https://example.com/{company}', 'source': 'sample'}
        job = rank(job, profile['skills'], profile['role'], profile['location'], True)
        job = job and w.enrich(job, profile)
        if job:
            jobs.append(job)
    jobs.sort(key=w.opportunity_order)
    with w.db() as c:
        w.put(c, 'profile', profile)
        for job in jobs:
            c.execute('INSERT INTO jobs VALUES(?,?,?,1)', (job['id'], w.dumps(job), ago(0)))
        w.put(c, 'latest_job_ids', [j['id'] for j in jobs])
        w.put(c, 'scan', {'at': ago(0), 'fetched': len(JOBS), 'matched': len(jobs), 'eligible_matches': len(jobs), 'boards_attempted': 1,
                          'boards_succeeded': 1, 'errors': [], 'status': 'complete', 'note': 'Invented sample listings. Run a scan to fetch live public jobs.'})
        stages = ('Saved', 'Ready for review', 'Applied', 'Interview')
        for number, (company, _, _, _, final) in enumerate(JOBS):
            identifier = f'sample:{company}:{number}'
            if final is None or identifier not in {j['id'] for j in jobs}:
                continue
            path = stages[:stages.index(final) + 1]
            for step, stage in enumerate(path):
                receipt = 'SAMPLE-CONFIRMATION' if stage in ('Applied', 'Interview') else ''
                c.execute('INSERT INTO applications VALUES(?,?,?,?) ON CONFLICT(job_id) DO UPDATE SET status=excluded.status,receipt=excluded.receipt,updated=excluded.updated',
                          (identifier, stage, receipt, ago(len(path) - step)))
            c.execute('INSERT INTO planning VALUES(?,?,?)', (identifier, 'Sample note: review the role before the next step.', (now + timedelta(days=4 + number)).date().isoformat()))
        c.execute("INSERT INTO contacts VALUES('hiring@example.com','Sample Hiring Team','orchid-sample','https://example.com/orchid-sample',0)")
        c.execute("INSERT INTO outreach(id,email,job_id,subject,body,kind,status,created) VALUES('sample-draft','hiring@example.com','sample:orchid-sample:0',?,?,'introduction','draft',?)",
                  ('Interest in Graduate Software Engineer', 'Hello,\n\nThis is a sample draft. The demo cannot send email.\n\nRegards,\nDemo Candidate', ago(1)))
        start = now + timedelta(days=3)
        c.execute("INSERT INTO interviews VALUES('sample-interview','Sample technical interview',?,?,'created',NULL,NULL)", (start.isoformat(), (start + timedelta(hours=1)).isoformat()))
        w.audit(c, 'demo.created', 'Invented sample records')
