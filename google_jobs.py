"""Optional Google Jobs listings through SerpApi. Off without a key file and until the user turns it on.

Only the target role, the experience word and the location are sent. Results are cached for most of a day and
shared between accounts, because the free plan allows 250 searches a month.
"""
import hashlib, json, os, re, sqlite3, time
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import requests
import tenancy
from app import INDIAN_CITIES, norm, safe_url

TTL = 20 * 3600
PER_SCAN, PER_ACCOUNT_DAY, PER_DAY, KEEP_LEFT = 4, 8, 16, 10
# Employer career systems, where the listing is the employer's own application page.
EMPLOYER_HOSTS = ('greenhouse.io', 'lever.co', 'ashbyhq.com', 'myworkdayjobs.com', 'workday.com', 'smartrecruiters.com', 'icims.com',
                  'zohorecruit.com', 'zohorecruit.in', 'keka.com', 'darwinbox.in', 'darwinbox.com', 'freshteam.com', 'workable.com',
                  'recruitee.com', 'teamtailor.com', 'bamboohr.com', 'successfactors.com', 'successfactors.eu', 'oraclecloud.com', 'eightfold.ai')
PORTAL_HOSTS = ('linkedin.com', 'naukri.com', 'indeed.com', 'foundit.in', 'instahyre.com', 'cutshort.io', 'wellfound.com', 'internshala.com',
                'unstop.com', 'glassdoor.co.in', 'glassdoor.com', 'shine.com', 'hirist.tech', 'iimjobs.com', 'apna.co')
STATES = ('andhra pradesh', 'arunachal pradesh', 'assam', 'bihar', 'chhattisgarh', 'goa', 'gujarat', 'haryana', 'himachal pradesh', 'jharkhand',
          'karnataka', 'kerala', 'madhya pradesh', 'maharashtra', 'manipur', 'meghalaya', 'mizoram', 'nagaland', 'odisha', 'punjab', 'rajasthan',
          'sikkim', 'tamil nadu', 'telangana', 'tripura', 'uttar pradesh', 'uttarakhand', 'west bengal', 'delhi', 'chandigarh', 'puducherry',
          'jammu and kashmir', 'ladakh')
GENERIC_COMPANY = {'the', 'india', 'group', 'global', 'technologies', 'technology', 'solutions', 'services', 'systems', 'software', 'private', 'limited'}


class Unavailable(Exception):
    pass


def key():
    path = os.environ.get('CAREERPILOT_SERPAPI_KEY_FILE')
    if not path or os.environ.get('CAREERPILOT_DEMO') == '1':
        return None
    try:
        value = Path(path).read_text(encoding='utf-8-sig').strip()
    except OSError:
        return None
    return value if re.fullmatch(r'[0-9a-f]{64}', value) else None


def enabled():
    return key() is not None


@contextmanager
def store():
    if tenancy.multi_user():
        folder = tenancy.accounts_dir() / 'public-catalogue'
    else:
        import workspace
        folder = workspace.db_path().parent
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(sqlite3.connect(folder / 'google-jobs.sqlite3', timeout=10)) as c, c:
        c.execute('CREATE TABLE IF NOT EXISTS answers(query TEXT PRIMARY KEY,at REAL NOT NULL,jobs TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS spent(day TEXT NOT NULL,who TEXT NOT NULL,n INTEGER NOT NULL,PRIMARY KEY(day,who))')
        yield c


def in_india(place):
    text = norm(place)
    return any(re.search(r'\b' + re.escape(name) + r'\b', text) for name in ('india', *INDIAN_CITIES, *STATES))


def queries(profile):
    """At most PER_SCAN search phrases, the first role first."""
    roles = list(dict.fromkeys(norm(r) for r in re.split(r'[,;|]', profile.get('role', '')) if norm(r)))[:PER_SCAN]
    level, years = profile.get('level', 'any'), profile.get('experience_years')
    if level == 'any' and years is not None and years < 2:
        level = 'early'
    words = {'early': ('intern', 'fresher'), 'intern': ('intern',), 'entry': ('fresher',)}.get(level, ('',))
    first = [s.strip() for s in profile.get('location', '').split(',') if s.strip()]
    place = '' if not first or norm(first[0]) in ('india', 'remote', 'anywhere') else ' in ' + first[0]
    return [(f'{role} {word}'.strip() + place)[:200] for word in words for role in roles][:PER_SCAN]


def link_kind(url, company):
    """'employer' for the company's own site or its career system, 'portal' for a known job site, else 'other'."""
    host = (urlsplit(url).hostname or '').lower()
    under = lambda names: any(host == n or host.endswith('.' + n) for n in names)
    if under(EMPLOYER_HOSTS):
        return 'employer'
    if under(PORTAL_HOSTS):
        return 'portal'
    parts = host.split('.')
    label = parts[-3] if len(parts) > 2 and parts[-2] in ('co', 'com', 'net', 'org', 'ac', 'gov') and len(parts[-1]) == 2 else parts[-2] if len(parts) > 1 else host
    label = re.sub(r'[^a-z0-9]', '', label)
    words = [x for x in re.findall(r'[a-z0-9]+', company.casefold()) if x not in GENERIC_COMPANY]
    return 'employer' if words and (label == ''.join(words) or len(words[0]) >= 4 and label in (words[0], words[0] + 'group', words[0] + 'india', words[0] + 'careers')) else 'other'


def clean_link(url):
    parts = urlsplit(safe_url(url))
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not k.lower().startswith('utm_')]
    return urlunsplit(parts._replace(query=urlencode(query))) if parts.scheme else ''


def salary_text(value):
    """'₹15K–₹30K a month' in the form the salary reader understands. Unknown forms are left out."""
    m = re.fullmatch(r'₹\s*([\d.,]+)\s*([KL]?)(?:\s*[-–—]\s*₹?\s*([\d.,]+)\s*([KL]?))?\s+an?\s+(month|year)', str(value or '').strip(), re.I)
    if not m:
        return ''
    scale = {'': 1, 'k': 1000, 'l': 100000}
    try:
        amounts = [int(round(float(n.replace(',', '')) * scale[u.lower()])) for n, u in ((m[1], m[2]), (m[3], m[4])) if n]
    except ValueError:
        return ''
    return 'Salary shown by Google Jobs: ' + ' - '.join(f'₹{a:,}' for a in amounts) + ' per ' + m[5].lower()


def convert(row):
    title, company = str(row.get('title') or '').strip(), str(row.get('company_name') or '').strip()
    links, seen = [], set()
    for option in row.get('apply_options') or []:
        url = clean_link(option.get('link'))
        if url and url not in seen:
            seen.add(url)
            links.append({'title': str(option.get('title') or '')[:80], 'url': url, 'kind': link_kind(url, company)})
    links.sort(key=lambda x: ('employer', 'portal', 'other').index(x['kind']))
    if not title or not company or not links:
        return None
    place = str(row.get('location') or '').strip()
    if norm(place) == 'anywhere':
        place = 'Remote'
    found = row.get('detected_extensions') or {}
    salary = salary_text(found.get('salary'))
    identity = '|'.join(re.sub(r'\W+', ' ', x.casefold()).strip() for x in (company, title, place))
    job = {'id': 'google:' + hashlib.sha256(identity.encode()).hexdigest()[:32], 'company': company[:150], 'title': title[:300], 'location': place[:200],
           'description': (str(row.get('description') or '')[:15900] + ('\n' + salary if salary else '')), 'url': links[0]['url'], 'source': 'google',
           'link_kind': links[0]['kind'], 'apply_links': links[:5], 'posted_text': str(found.get('posted_at') or '')[:40]}
    if norm(found.get('schedule_type')) == 'internship':
        job['employment_type'] = 'Intern'
    return job


def searches_left(secret):
    """Reading the account does not use a search."""
    try:
        r = requests.get('https://serpapi.com/account.json', params={'api_key': secret}, timeout=(5, 15), allow_redirects=False)
        return int(r.json()['total_searches_left']) if r.status_code == 200 else 0
    except (requests.RequestException, ValueError, KeyError, TypeError):
        raise Unavailable('Google Jobs could not be reached') from None


def reserve(who, day):
    """Count a search before it is sent, so parallel scans cannot pass the limits."""
    with store() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('DELETE FROM spent WHERE day<>?', (day,))
        total = c.execute('SELECT COALESCE(SUM(n),0) FROM spent').fetchone()[0]
        mine = c.execute('SELECT COALESCE(SUM(n),0) FROM spent WHERE who=?', (who,)).fetchone()[0]
        if total >= PER_DAY or mine >= PER_ACCOUNT_DAY:
            return False
        c.execute('INSERT INTO spent VALUES(?,?,1) ON CONFLICT(day,who) DO UPDATE SET n=n+1', (day, who))
        return True


def ask(secret, phrase, india):
    params = {'engine': 'google_jobs', 'q': phrase, 'hl': 'en', 'api_key': secret} | ({'location': 'India', 'gl': 'in'} if india else {})
    try:
        r = requests.get('https://serpapi.com/search.json', params=params, timeout=(5, 45), allow_redirects=False)
        data = r.json()
    except (requests.RequestException, ValueError):  # the exception text would contain the key
        raise Unavailable('Google Jobs did not answer') from None
    if r.status_code != 200 or not isinstance(data, dict):
        raise Unavailable(f'Google Jobs refused the search ({r.status_code})')
    rows = data.get('jobs_results')
    if not isinstance(rows, list):
        if 'returned any results' in str(data.get('error', '')):
            return []
        raise Unavailable('Google Jobs returned an unexpected answer')
    jobs = [j for j in map(convert, rows) if j]
    for j in jobs:  # the search was for India, so an Indian state or "Anywhere" alone means India
        if india and 'india' not in norm(j['location']) and (j['location'] in ('', 'Remote') or in_india(j['location'])):
            j['location'] = (j['location'] + ', India').lstrip(', ')
    return jobs


def search(profile, clock=time.time):
    """Listings for one profile and a report. Never raises for provider problems."""
    report = {'searches': 0, 'cached': 0, 'found': 0, 'note': ''}
    secret, phrases = key(), queries(profile)
    if not secret:
        return [], report | {'note': 'Google Jobs is not set up on this server.'}
    if not phrases:
        return [], report | {'note': 'Enter a target role to search Google Jobs.'}
    india = not profile.get('location', '').strip() or in_india(profile['location'])
    now, jobs, left = clock(), {}, None
    day = time.strftime('%Y-%m-%d', time.gmtime(now))
    who = tenancy.current().id if tenancy.multi_user() else 'local'
    for phrase in phrases:
        name = hashlib.sha256(json.dumps([phrase, india]).encode()).hexdigest()
        with store() as c:
            row = c.execute('SELECT jobs FROM answers WHERE query=? AND at>? AND at<=?', (name, now - TTL, now)).fetchone()
        if row:
            found = json.loads(row[0])
            report['cached'] += 1
        else:
            try:
                if left is None:
                    left = searches_left(secret)
                if left <= KEEP_LEFT:
                    report['note'] = 'The monthly Google Jobs limit is nearly used. Saved results are still shown.'
                    continue
                if not reserve(who, day):
                    report['note'] = "Today's Google Jobs limit is used. New searches run again tomorrow."
                    continue
                found = ask(secret, phrase, india)
                left -= 1
                report['searches'] += 1
            except Unavailable as problem:
                report.update(note=str(problem), failed=True)
                continue
            with store() as c:
                c.execute('DELETE FROM answers WHERE at<=?', (now - TTL,))
                c.execute('INSERT OR REPLACE INTO answers VALUES(?,?,?)', (name, now, json.dumps(found, ensure_ascii=False)))
        for j in found:
            jobs.setdefault(j['id'], j)
    report['found'] = len(jobs)
    return list(jobs.values()), report
