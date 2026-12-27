"""CareerPilot 0.2: durable local career orchestration, review-first actions."""
import os, sqlite3, json, time, threading, secrets, re, base64, hashlib
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlencode, quote
from email.message import EmailMessage
from email.utils import parseaddr
import requests
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
import tenancy
from app import app, Search, jobs as search_jobs, Draft, draft as make_draft, safe_url,title_fit,location_fit,canonical,rank,PROGRAMME_REASON

ROOT=Path(__file__).resolve().parent
DB=Path(os.environ.get('CAREERPILOT_DB',str(ROOT/'data'/'workspace.sqlite3')))
# Proxies to the current account's state, or the one default state in single-user mode.
LOCK=tenancy.StateLock('write_lock')
SCAN_LOCK=tenancy.StateLock('scan_lock')
SCAN_PROGRESS=tenancy.StateDict('scan_progress')
GOOGLE_LOCK=tenancy.StateLock('google_lock')
STOP=threading.Event()
TOKEN=tenancy.StateDict('token')
OAUTH_STATES=tenancy.StateDict('oauth_states')
# Bound simultaneous scans across all accounts; background work can hold at most two.
SCAN_SLOTS=threading.BoundedSemaphore(3)
SCOPES=['https://www.googleapis.com/auth/gmail.send','https://www.googleapis.com/auth/gmail.readonly','https://www.googleapis.com/auth/calendar.events']
REDIRECT=os.environ.get('CAREERPILOT_GOOGLE_REDIRECT','http://127.0.0.1:8000/api/workspace/google/callback')
GMAIL='https://gmail.googleapis.com/gmail/v1/users/me'
CAL='https://www.googleapis.com/calendar/v3/calendars/primary/events'
STATUS=['Saved','Preparing','Ready for review','Approved for application','Applied','Recruiter replied','Interview','Offer','Rejected','Withdrawn','Not a fit']
def now(): return datetime.now(timezone.utc).isoformat()
def fail(code,message): raise HTTPException(code,message)
def dumps(x): return json.dumps(x,ensure_ascii=False)
def loads(x): return json.loads(x)
def db_path():return tenancy.db_path(DB)
@contextmanager
def db():
    path=db_path()
    path.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(path,timeout=15); c.row_factory=sqlite3.Row
    try:
        c.execute('PRAGMA foreign_keys=ON')
        c.executescript("""
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,data TEXT NOT NULL,seen TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS applications(job_id TEXT PRIMARY KEY,status TEXT NOT NULL,receipt TEXT NOT NULL DEFAULT '',updated TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS planning(
            job_id TEXT PRIMARY KEY REFERENCES applications(job_id) ON DELETE CASCADE,
            notes TEXT NOT NULL, deadline TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS transitions(
            id INTEGER PRIMARY KEY, job_id TEXT REFERENCES applications(job_id) ON DELETE CASCADE,
            stage TEXT NOT NULL, at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS by_job ON transitions(job_id,id);
        CREATE INDEX IF NOT EXISTS applications_page_order ON applications(updated DESC,job_id);
        CREATE INDEX IF NOT EXISTS applications_stage_page_order ON applications(status,updated DESC,job_id);
        CREATE TRIGGER IF NOT EXISTS first_stage AFTER INSERT ON applications BEGIN
            INSERT INTO transitions(job_id,stage,at) VALUES(new.job_id,new.status,new.updated);
        END;
        CREATE TRIGGER IF NOT EXISTS next_stage AFTER UPDATE OF status ON applications
        WHEN old.status<>new.status BEGIN
            INSERT INTO transitions(job_id,stage,at) VALUES(new.job_id,new.status,new.updated);
        END;
        CREATE TABLE IF NOT EXISTS contacts(email TEXT PRIMARY KEY,name TEXT NOT NULL,company TEXT NOT NULL,source TEXT NOT NULL,optout INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS outreach(id TEXT PRIMARY KEY,email TEXT NOT NULL REFERENCES contacts(email),job_id TEXT,subject TEXT NOT NULL,body TEXT NOT NULL,kind TEXT NOT NULL,status TEXT NOT NULL,created TEXT NOT NULL,sent TEXT,thread TEXT,message_id TEXT,parent TEXT UNIQUE,reply TEXT,provider_id TEXT);
        CREATE TABLE IF NOT EXISTS interviews(id TEXT PRIMARY KEY,title TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,status TEXT NOT NULL,provider_id TEXT,link TEXT);
        CREATE TABLE IF NOT EXISTS email_applications(job_id TEXT PRIMARY KEY,recipient TEXT NOT NULL,status TEXT NOT NULL,created TEXT NOT NULL,provider_id TEXT);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,at TEXT NOT NULL,action TEXT NOT NULL,detail TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS private_library(id TEXT PRIMARY KEY,kind TEXT NOT NULL,created TEXT NOT NULL,expires TEXT NOT NULL,payload BLOB NOT NULL);
        CREATE INDEX IF NOT EXISTS library_expiry ON private_library(expires);
        """)
        yield c; c.commit()
    except BaseException: c.rollback(); raise
    finally: c.close()
def audit(c,action,detail): c.execute('INSERT INTO audit(at,action,detail) VALUES(?,?,?)',(now(),action,detail[:500]))
def setting(c,k,default):
    r=c.execute('SELECT v FROM settings WHERE k=?',(k,)).fetchone()
    return loads(r['v']) if r else default
def put(c,k,v): c.execute('INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v',(k,dumps(v)))
class Profile(BaseModel):
    name:str=Field(default='',max_length=120)
    skills:list[str]=Field(default_factory=list,max_length=100)
    target_skills:list[str]=Field(default_factory=list,max_length=30)
    role:str=Field(default='',max_length=150)
    location:str=Field(default='',max_length=150)
    technical_only:bool=True
    boards:list[str]=Field(default_factory=list,max_length=120)
    experience_years:int|None=Field(default=None,ge=0,le=50)
    graduation_year:int|None=Field(default=None,ge=1950,le=2100)
    minimum_match:int=Field(default=0,ge=0,le=95)
    min_monthly_inr:int=Field(default=0,ge=0,le=10000000)
    level:str=Field(default='any',pattern='^(any|intern|entry|early|experienced)$')
    google_jobs:bool=False
    scheduled:bool=False
    auto_prepare:bool=False
    interval_hours:int=Field(default=6,ge=1,le=168)
    evidence:str=Field(default='',max_length=3000)
class Application(BaseModel):
    job_id:str
    status:str
    receipt:str=Field(default='',max_length=500)
    notes:str|None=Field(default=None,max_length=2000)
    deadline:str|None=Field(default=None,max_length=10)
    expected_updated:str|None=None
class Skip(BaseModel):
    job_id:str=Field(max_length=500)
    skipped:bool=True
class Unsave(BaseModel):
    job_id:str=Field(max_length=500)
class Contact(BaseModel):
    email:str=Field(max_length=254)
    name:str=Field(default='Hiring Team',max_length=120)
    company:str=Field(min_length=1,max_length=150)
    source:str=Field(max_length=1000)
class Outreach(BaseModel):
    email:str
    job_id:str
    evidence:str=Field(default='',max_length=700)
class EditDraft(BaseModel):
    subject:str=Field(min_length=1,max_length=180)
    body:str=Field(min_length=1,max_length=6000)
class Approval(BaseModel):
    confirm:bool=False
    revision:str=''
class Interview(BaseModel):
    title:str=Field(min_length=1,max_length=180)
    start:datetime
    end:datetime
    confirm:bool=False
def digest(r): return hashlib.sha256(dumps([r['email'],r['subject'],r['body']]).encode()).hexdigest()
def salary_monthly(text):
    # Only explicit INR amounts with an explicit monthly/annual unit. Unknown is never guessed.
    pattern=r'(?:₹|INR\s*|Rs\.?\s*)([\d,]+)(?:\s*(?:-|–|to)\s*(?:₹|INR\s*|Rs\.?\s*)?([\d,]+))?\s*(?:/\s*|per\s+|a\s+)(month|year|annum)\b'
    m=re.search(pattern,text,re.I)
    if not m:return None
    low=int(m.group(1).replace(',','')); high=int((m.group(2) or m.group(1)).replace(',',''))
    if high<low:return None
    unit=m.group(3).lower()
    return {'min':low if unit=='month' else low//12,'max':high if unit=='month' else high//12,'evidence':m.group(0)}
YEARS=re.compile(r'(?<![\d.$₹])(\d{1,2})(?:\.\d)?\s*\+?\s*(?:(?:[-–—]|to)\s*\d{1,2}\s*\+?\s*)?(?:years?|yrs?)\b',re.I)
NOT_REQUIRED=re.compile(r'\b(?:preferred|nice to have|bonus|up to|less than|under|past|last|next|previous|every|within|founded|for (?:over|more than|nearly|almost|about))[^\S\n]*(?:the[^\S\n]+)?[:\-]?[^\S\n]*\Z',re.I)
NOT_EXPERIENCE=re.compile(r"\s*[-,]?\s*(?:old|ago|degree|diploma|program(?:me)?|course|warranty|contract|bond|commitment|plan|anniversary|history|in business|in a row|of (?:age|growth|innovation|operations?|history|existence|funding|runway|service)\b)",re.I)
EXPERIENCE_BEFORE=re.compile(r'\b(?:experience|exp|at least|minimum|min|more than|typically|requires?)\b[^\n.]*$',re.I)
EXPERIENCE_AFTER=re.compile(r"['’]?\s*(?:(?:of|in|as|with|across|working|building|leading|managing)\b|[^\n.]{0,60}\b(?:experience|exp|exposure|expertise)\b)",re.I)
def experience_minimum(description):
    # Extract explicit numeric experience requirements; not verified eligibility.
    values=[]
    for m in YEARS.finditer(description):
        before,after=description[max(0,m.start()-40):m.start()],description[m.end():m.end()+90]
        if NOT_REQUIRED.search(before) or NOT_EXPERIENCE.match(after):continue
        if EXPERIENCE_AFTER.match(after) or EXPERIENCE_BEFORE.search(before):values.append(int(m.group(1)))
    return max(values) if values else None

def level_hint(title,description):
    t=title.casefold()
    if re.search(r'\b(?:senior|sr\.?|staff|principal|lead|manager|director|head|architect)\b',t):return 'experienced'
    if re.search(r'\b(?:intern|internship|trainee|apprentice)s?\b',t):return 'intern'
    # Numbered grades above one, such as "Engineer 2", "SDE-III" or "Data Scientist III".
    if re.search(r'\b(?:engineer|developer|scientist|analyst|specialist|sde|swe)\s*[-,]?\s*(?:ii|iii|iv|v|[2-9])\b',t):return 'experienced'
    if re.search(r'\b(junior|graduate|entry.level|associate|new grad|freshers?)\b',t):return 'entry'
    return 'unknown'
FEE=re.compile(r'\b(?:pay (?:a |the )?(?:registration|application|training) fee|send money|wire funds|(?:registration|application|training|course|enrol?lment|certificat(?:e|ion)|processing|joining) (?:fees?|charges?)|(?:refundable|security) deposit)\b',re.I)
def payment_language(description):
    """A request for money from the applicant. 'No registration fee' and similar denials do not count."""
    return any(not re.search(r"\b(?:no|not|never|without|zero|free of|don.t|doesn.t|does not|do not)\b[^.\n]*$",description[max(0,m.start()-60):m.start()],re.I) for m in FEE.finditer(description))
def level_from_years(level,years):
    """Stated years decide only when the title says nothing: '0-2 years' is entry level, '3+ years' is not."""
    if level!='unknown' or years is None:return level
    return 'experienced' if years>=2 else 'entry'
def deadline_hint(description, today=None):
    """Only explicit, unambiguous calendar dates; never infer a closing date."""
    today=today or datetime.now(timezone.utc).date()
    pattern=r'\b(?:application\s+(?:deadline|closing date)|applications?\s+close(?:s)?|apply\s+(?:by|before)|submit\s+(?:your\s+)?application\s+by)\s*[:\-]?\s*(?:on\s+)?(\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})\b'
    found={}
    for m in re.finditer(pattern,description or '',re.I):
        raw=m.group(1).replace(',','')
        for fmt in ('%Y-%m-%d','%d %B %Y','%d %b %Y','%B %d %Y','%b %d %Y'):
            try:
                day=datetime.strptime(raw,fmt).date()
            except ValueError:continue
            if 2000<=day.year<=2100:found[day.isoformat()]=m.group(0)
            break
    if len(found)!=1:
        return {'status':'ambiguous' if found else 'unknown','date':None,'evidence':list(found.values())[:5]}
    date,evidence=next(iter(found.items()))
    delta=(datetime.fromisoformat(date).date()-today).days
    # Allow one calendar day for the employer's unspecified timezone.
    return {'status':'past' if delta< -1 else 'near' if delta<=3 else 'mentioned','date':date,'evidence':[evidence]}

def opportunity_review_flags(job):
    flags=[]
    deadline=deadline_hint(job.get('description',''))
    if deadline['status']=='past':flags.append('Explicit application deadline appears past; verify current listing before applying.')
    if deadline['status']=='ambiguous':flags.append('Conflicting application deadlines; verify the official listing.')
    return flags

def target_skill_priority(job,profile):
    targets=list(dict.fromkeys(canonical(s) for s in profile.get('target_skills',[]) if s.strip()))
    supplied={canonical(s) for s in profile.get('skills',[])}
    targets=[s for s in targets if s in supplied]
    matches={s.casefold():s for s in job.get('matched',[])}
    return {'matches':[matches[s] for s in targets if s in matches],
            'coverage':round(100*sum(s in matches for s in targets)/len(targets)) if targets else None}

def opportunity_order(job):
    flagged=bool(job.get('review_flags')) or job.get('graduation_hint',{}).get('status')=='review'
    score=job.get('score')
    base=score if score is not None else -1
    coverage=job.get('target_priority',{}).get('coverage')
    # Ranking preference is separate from the heuristic match score.
    priority=base+(15*coverage/100 if score is not None and coverage is not None else 0)
    return (flagged,bool(job.get('above_level')),bool(job.get('eligibility_checks')),-priority,-base,job.get('id',''))

def merge_locations(jobs):
    """Fold one opening repeated per city into its best-ranked listing. Expects ranked input."""
    kept={}
    for job in jobs:
        text=re.sub(r'\W+',' ',(job.get('title','')+'|'+job.get('description','')).casefold())
        key=(job.get('source'),job.get('company'),hashlib.sha256(text.encode()).hexdigest())
        first=kept.setdefault(key,job)
        if first is not job:first.setdefault('other_locations',[]).append({'location':job.get('location',''),'url':job.get('url','')})
    return list(kept.values())

def enrich(j,p):
    j=dict(j)
    title_ok,_,title_reason=title_fit(j.get('title',''),p.get('role',''),p.get('technical_only',False))
    if not title_ok:return None
    checks=[]
    if title_reason==PROGRAMME_REASON:checks.append('The title does not name your field. Check which branches and skills it accepts.')
    if not location_fit(j.get('location',''),p.get('location','')):return None
    j['salary']=salary_monthly(j.get('description',''));j['level_hint']=level_hint(j['title'],j.get('description',''))
    j['experience_minimum']=experience_minimum(j.get('description',''))
    if j.get('employment_type')=='Intern' and j['level_hint']!='experienced':j['level_hint']='intern'
    years=j['experience_minimum']
    j['level_hint']=level_from_years(j['level_hint'],years)
    # Without stated experience the reader is assumed to be early in their career: senior roles stay visible, but last.
    stated=p.get('experience_years')
    j['above_level']=j['level_hint']=='experienced' and p['level']!='experienced' and (stated is None or stated<2)
    if p['min_monthly_inr'] and (not j['salary'] or j['salary']['min']<p['min_monthly_inr']):return None
    desired=p['level']
    actual=j['level_hint']
    if desired=='early':
        if actual not in ('entry','intern'):return None
    elif desired!='any' and actual!=desired:return None
    candidate_years=p.get('experience_years')
    accepted=candidate_years if candidate_years is not None else 1 if desired not in ('any','experienced') else None
    if accepted is not None and years is not None and years>accepted:
        # One year more than stated, or a title addressed to freshers, is a question for the reader, not a rejection.
        near=candidate_years is not None and years-candidate_years<=1
        if not near and not re.search(r'\bfreshers?\b',j['title'],re.I):return None
        checks.append(f"The listing mentions {years} year{'' if years==1 else 's'} of experience"+(f'; your profile says {candidate_years}' if candidate_years is not None else '')+'. Check that you qualify.')
    j['eligibility_checks']=checks
    from discovery import graduation_hint
    j['graduation_hint']=graduation_hint(j.get('description',''),p.get('graduation_year'))
    # A single matching keyword cannot justify a perfect score; cap sparse evidence.
    n=len(j.get('matched',[]))+len(j.get('missing',[]))
    from app import skills_in
    from skills import explain_fit
    j['fit']=explain_fit(j['title'],j.get('description',''),j.get('matched',[]),j.get('missing',[]))
    evidence={skill.casefold() for skill in skills_in(p.get('evidence',''))}
    j['evidence_skills']=[skill for skill in j.get('matched',[]) if skill.casefold() in evidence]
    j['target_priority']=target_skill_priority(j,p)
    j['deadline_hint']=deadline_hint(j.get('description',''))
    j['review_flags']=opportunity_review_flags(j)
    if j['level_hint']=='experienced' and candidate_years is not None and candidate_years<2:
        j['review_flags'].append('Experienced title with limited candidate experience; verify requirements.')
    if payment_language(j.get('description','')):
        j['review_flags'].append('Payment language detected. Verify the employer and never pay to apply.')
    score=j.get('score')
    if score is not None:
        j['base_score']=score
        score+=min(10,5*len(j['evidence_skills']))
        cap=55 if n<=1 else 75 if n<=3 else 95
        if j['level_hint']=='unknown':cap=min(cap,80)
        if j['level_hint']=='experienced' and p['level']=='any':cap=min(cap,65)
        j['score']=min(score,cap)
    if p.get('minimum_match',0) and (j.get('score') is None or j['score']<p['minimum_match']):return None
    return j
# Bound expensive password checks on the single-user private server.
from collections import deque
auth_failures=deque(maxlen=12)

@app.middleware('http')
async def local_guard(request:Request,call_next):
    # This is a desktop-style local service, not a public multi-tenant deployment.
    public=tenancy.public_host()
    if public:
        # Host platforms probe the health path with their own host name.
        if request.url.path!='/api/health':
            if request.headers.get('host','').lower().removesuffix(':443')!=public:
                return JSONResponse({'detail':'Unknown host'},421)
            if request.headers.get('x-forwarded-proto','https').split(',')[0].strip()=='http':
                return RedirectResponse(tenancy.public_origin()+request.url.path,308)
    elif request.url.hostname not in ('127.0.0.1','localhost','testserver'):
        return JSONResponse({'detail':'Local workspace only'},403)
    if tenancy.multi_user():
        import accounts
        return secure_headers(request,await accounts.guard(request,call_next))
    auth_file=os.environ.get('CAREERPILOT_AUTH_FILE')
    if auth_file and request.url.path!='/api/health':
        current=time.monotonic()
        if len(auth_failures)==auth_failures.maxlen and current-auth_failures[0]<60:
            return JSONResponse({'detail':'Too many failed attempts. Retry in one minute.'},429,
                                headers={'Retry-After':'60','Cache-Control':'no-store'})
        from private_auth import check_header
        from starlette.concurrency import run_in_threadpool
        allowed=await run_in_threadpool(check_header,request.headers.get('authorization',''),auth_file)
        if not allowed:
            if request.headers.get("authorization"):auth_failures.append(time.monotonic())
            return JSONResponse({'detail':'Private instance authentication required'},401,headers={'WWW-Authenticate':'Basic realm="CareerPilot private instance", charset="UTF-8"','Cache-Control':'no-store'})
    if request.url.path.startswith('/api/workspace') and request.method not in ('GET','HEAD','OPTIONS'):
        origin=request.headers.get('origin')
        if request.headers.get('x-careerpilot')!='local' or (origin and origin!=str(request.base_url).rstrip('/')):
            return JSONResponse({'detail':'Local same-origin request required'},403)
    return secure_headers(request,await call_next(request))
def secure_headers(request,response):
    if tenancy.public_host():response.headers['Strict-Transport-Security']='max-age=31536000'
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['X-Frame-Options']='DENY'
    response.headers['Permissions-Policy']='camera=(), geolocation=(), microphone=(self)'
    response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; media-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    if request.url.path.startswith('/api/workspace'):response.headers['Cache-Control']='no-store'
    return response
app.state.workspace_enabled=True
@app.exception_handler(tenancy.TenantRequired)
def no_account(request,exc):return JSONResponse({'detail':'Sign in required'},401)
@app.get('/workspace')
def workspace():return FileResponse(ROOT/'static'/'workspace.html')
@app.get('/api/workspace')
def state():
    with db() as c:
        p=Profile.model_validate(setting(c,'profile',{})).model_dump()
        js=[]
        for r in c.execute('SELECT data,seen,active FROM jobs ORDER BY seen DESC'):
            j=loads(r['data']);j.update(seen=r['seen'],active=bool(r['active']));js.append(j)
        out=[]
        for r in c.execute('SELECT * FROM outreach ORDER BY created DESC LIMIT 200'):
            j=dict(r);j['revision']=digest(j);out.append(j)
        applications = {r['job_id']:dict(r,history=[]) for r in c.execute(
            'SELECT * FROM applications LEFT JOIN planning USING(job_id) ORDER BY updated DESC')}
        for r in c.execute('SELECT * FROM transitions ORDER BY id'):
            applications[r['job_id']]['history'].append(dict(r))
        return {'account':tenancy.current().id if tenancy.multi_user() else None,'demo':tenancy.is_demo(),'profile':p,'jobs':js,'latest_job_ids':setting(c,'latest_job_ids',[]),'skipped_job_ids':setting(c,'skipped_job_ids',[]),'applications':list(applications.values()),'contacts':[dict(r) for r in c.execute('SELECT * FROM contacts ORDER BY email')],'outreach':out,'interviews':[dict(r) for r in c.execute('SELECT * FROM interviews ORDER BY start DESC')],'audit':[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 80')],'scan':setting(c,'scan',{}),'source_health':setting(c,'source_health',{}),'scan_checkpoint':setting(c,'scan_checkpoint',{}),'email_applications':[dict(r) for r in c.execute('SELECT * FROM email_applications ORDER BY created DESC')],'google_account':TOKEN.get('account',''),'google':bool(TOKEN.get('access_token')),'google_jobs_ready':google_jobs_ready(),'google_configured':bool(os.environ.get('GOOGLE_CLIENT_ID') and os.environ.get('GOOGLE_CLIENT_SECRET'))}
def google_jobs_ready():
    import google_jobs
    return google_jobs.enabled()
@app.put('/api/workspace/profile')
def profile(p:Profile):
    if tenancy.is_demo():
        import demo
        p.scheduled=False
        extra=[b for b in p.boards if b not in demo.BOARDS]
        if extra:fail(422,'The demo can only scan: '+', '.join(demo.BOARDS))
    supplied={s.strip().casefold():s.strip() for s in p.skills if s.strip()}
    chosen=list(dict.fromkeys(s.strip().casefold() for s in p.target_skills if s.strip()))
    if any(s not in supplied for s in chosen):fail(422,'Target skills must be selected from your confirmed candidate skills')
    p.target_skills=[supplied[s] for s in chosen]
    for b in p.boards:
        if not re.fullmatch(r'(greenhouse|lever|ashby):[a-z0-9][a-z0-9_-]{0,79}',b):fail(422,'Invalid public ATS board: '+b)
    with db() as c:
        old=Profile.model_validate(setting(c,'profile',{})).model_dump()
        new=p.model_dump()
        search_fields=('skills','target_skills','evidence','role','location','technical_only','boards','experience_years','graduation_year','minimum_match','min_monthly_inr','level','google_jobs')
        if any(old[k]!=new[k] for k in search_fields):put(c,'latest_job_ids',[])
        put(c,'profile',p.model_dump());audit(c,'profile.saved','Preferences saved; scheduling '+str(p.scheduled))
    return {'ok':True}

def review_scan_ready(c):
    checkpoint=setting(c,'scan_checkpoint',{})
    return checkpoint.get('status') not in ('running','interrupted','failed','cancelled') and setting(c,'scan',{}).get('status')!='failed'

def latest_jobs(c):
    skipped=set(setting(c,'skipped_job_ids',[]))
    ids=[i for i in setting(c,'latest_job_ids',[]) if i not in skipped]
    if not ids:return []
    marks=','.join('?' for _ in ids)
    return [loads(r['data']) for r in c.execute(
        f'SELECT data FROM jobs WHERE id IN ({marks})',ids)]


def fit_warnings(job,profile):
    """Recheck historical queue against current settings without deleting it."""
    if not job.get('title'):return []
    p=Profile.model_validate(profile).model_dump()
    problems=[flag for flag in job.get('review_flags',[]) if not flag.startswith(('Explicit application deadline','Conflicting application deadlines','Experienced title with limited candidate experience'))]
    problems.extend(opportunity_review_flags(job))
    ok,_,reason=title_fit(job['title'],p['role'],p['technical_only'])
    if not ok or reason==PROGRAMME_REASON:problems.append(reason)
    if p['location'] and not location_fit(job.get('location',''),p['location']):problems.append('Location preference not confirmed')
    years=experience_minimum(job.get('description',''))
    if p['experience_years'] is not None and years is not None and years>p['experience_years']:problems.append('Explicit experience exceeds preference')
    if p['experience_years'] is None and p['level'] not in ('any','experienced') and years is not None and years>=2:problems.append('Experience requires review')
    actual=level_hint(job['title'],job.get('description',''))
    if job.get('employment_type')=='Intern' and actual!='experienced':actual='intern'
    actual=level_from_years(actual,years)
    if actual=='experienced' and p['experience_years'] is not None and p['experience_years']<2:problems.append('Experienced title with limited candidate experience; verify requirements.')
    if p['level']=='early' and actual not in ('entry','intern') or p['level'] not in ('any','early') and actual!=p['level']:problems.append('Role seniority does not match')
    if p['min_monthly_inr']:
        salary=salary_monthly(job.get('description',''))
        if not salary or salary['min']<p['min_monthly_inr']:problems.append('Minimum compensation not confirmed')
    from discovery import graduation_hint
    if graduation_hint(job.get('description',''),p['graduation_year'])['status']=='review':problems.append('Graduation cohort requires review')
    if p['minimum_match'] and (job.get('score') or 0)<p['minimum_match']:problems.append('Saved match score below current threshold')
    return list(dict.fromkeys(problems))

SCAN_CANCEL=tenancy.StateEvent('scan_cancel')

@app.post('/api/workspace/cancel-scan')
def cancel_scan():
    if not SCAN_PROGRESS['running']:fail(409,'No active scan')
    SCAN_CANCEL.set()
    return {'requested':True}

def update_source_health(previous,boards,errors,eligible,stamp,sources=None):
    """Bounded diagnostic history for configured public boards; counts after fit filters."""
    failed={e.get('board') for e in errors}
    counts={}
    for job in eligible:
        board=job.get('source','')+':'+job.get('company','')
        counts[board]=counts.get(board,0)+1
    out={}
    for board in boards:
        old=previous.get(board,{})
        ok=board not in failed
        info=(sources or {}).get(board,{})
        cached=ok and info.get('cached',False)
        out[board]={'last_attempt':stamp,'status':'cached' if cached else 'responded' if ok else 'failed',
                    'last_success':info.get('fetched_at',stamp) if ok else old.get('last_success'),
                    'consecutive_failures':0 if ok else old.get('consecutive_failures',0)+1,
                    'eligible_in_response':counts.get(board,0) if ok else None}
    return out

def scan():
    if not SCAN_LOCK.acquire(False):fail(409,'Scan already running')
    try:
        if not SCAN_SLOTS.acquire(timeout=5):fail(503,'Other scans are running. Retry shortly.')
        try:return run_scan()
        finally:SCAN_SLOTS.release()
    finally:SCAN_LOCK.release()
def run_scan():
    try:
        with db() as c:p=Profile.model_validate(setting(c,'profile',{})).model_dump()
        import google_jobs
        use_google=p['google_jobs'] and google_jobs.enabled()
        if not p['boards'] and not use_google:fail(422,'Add at least one company board')
        # Preserve complete successful results from provider; do not mark jobs closed from truncated rankings.
        boards=list(dict.fromkeys(p['boards']))
        SCAN_CANCEL.clear()
        SCAN_PROGRESS.update(running=True,completed=0,total=len(boards))
        checkpoint={'status':'running','started':now(),'completed':0,'total':len(boards)}
        with db() as c:put(c,'scan_checkpoint',checkpoint)
        result={'jobs':[],'fetched':0,'errors':[],'sources':{}}
        for start in range(0,len(boards),8):
            if SCAN_CANCEL.is_set():fail(409,'Scan cancelled. Previous results retained.')
            batch=search_jobs(Search(boards=boards[start:start+8],skills=p['skills'],role=p['role'],location=p['location'],technical_only=p['technical_only'],limit=8000))
            result['jobs'].extend(batch['jobs']);result['fetched']+=batch['fetched'];result['errors'].extend(batch['errors']);result['sources'].update(batch.get('sources',{}))
            SCAN_PROGRESS['completed']=min(start+8,len(boards))
            checkpoint['completed']=SCAN_PROGRESS['completed']
            with db() as c:put(c,'scan_checkpoint',checkpoint)
        if SCAN_CANCEL.is_set():fail(409,'Scan cancelled. Previous results retained.')
        google={'searches':0,'cached':0,'found':0,'note':''}
        if use_google:
            rows,google=google_jobs.search(p)
            result['fetched']+=len(rows)
            # The employer's own board wins over the same opening found through Google.
            opening=lambda j:tuple(re.sub(r'\W+',' ',j[k].casefold()).strip() for k in ('company','title'))
            taken={opening(j) for j in result['jobs']}
            for j in rows:
                item=rank(j,p['skills'],p['role'],p['location'],p['technical_only'])
                if item and opening(item) not in taken:
                    taken.add(opening(item));result['jobs'].append(item)
        result['jobs']=list({x['id']:x for x in result['jobs']}.values())
        eligible=[x for j in result['jobs'] if (x:=enrich(j,p)) is not None]
        eligible.sort(key=opportunity_order)
        merged=merge_locations(eligible)
        items=merged[:100]
        with db() as c:
            if Profile.model_validate(setting(c,'profile',{})).model_dump()!=p:fail(409,'Settings changed during scan; run again')
            failed_boards={e.get('board') for e in result['errors']}
            responding=[b for b in boards if b not in failed_boards] or bool(google['searches'] or google['cached'])
            if responding:put(c,'latest_job_ids',[j['id'] for j in items])
            for j in items if responding else []:
                c.execute('INSERT INTO jobs(id,data,seen,active) VALUES(?,?,?,1) ON CONFLICT(id) DO UPDATE SET data=excluded.data,seen=excluded.seen,active=1',(j['id'],dumps(j),now()))
            report={'at':now(),'fetched':result['fetched'],'matched':len(items),'eligible_matches':len(eligible),'repeated_listings':len(eligible)-len(merged),'boards_attempted':len(boards),'boards_succeeded':len(boards)-len({e.get('board') for e in result['errors']}),'errors':result['errors'],'responding_boards':[b for b in boards if b not in {e.get('board') for e in result['errors']}],'note':'Latest scan only; top 100 after eligibility filters. Historical saved applications remain available. Listings are not guaranteed open.'}
            report['cached_boards']=[b for b,info in result['sources'].items() if info.get('cached')]
            report['google_jobs']=google if use_google else None
            report['status']='failed' if not responding else 'partial' if result['errors'] or google.get('failed') else 'complete'
            report['previous_matches_retained']=not responding and bool(setting(c,'latest_job_ids',[]))
            if report['previous_matches_retained']:report['note']='All boards failed. Previous matches retained for manual review only; rescan before preparing a queue.'
            checkpoint.update(status=report['status'],finished=now())
            put(c,'scan_checkpoint',checkpoint)
            put(c,'source_health',update_source_health(setting(c,'source_health',{}),boards,result['errors'],eligible,report['at'],result['sources']))
            put(c,'scan',report);audit(c,'jobs.scan',f"{len(items)} matches; {len(result['errors'])} provider errors")
        if p.get('auto_prepare') and report['boards_succeeded']>0:
            from workflow import prepare_review
            try:report['prepared']=prepare_review()
            except Exception:
                report['prepared']={'error':'Preparation failed; scan results remain saved'}
            with db() as c:put(c,'scan',report)
        return report
    except Exception:
        if 'checkpoint' in locals() and checkpoint['status']=='running':
            checkpoint.update(status='cancelled' if SCAN_CANCEL.is_set() else 'interrupted',finished=now())
            with db() as c:put(c,'scan_checkpoint',checkpoint)
        raise
    finally:
        SCAN_PROGRESS['running']=False
@app.get('/api/workspace/scan-progress')
def scan_progress():return dict(SCAN_PROGRESS)
@app.post('/api/workspace/scan')
def scan_endpoint():return scan()
@app.post('/api/workspace/application')
def application(a:Application):
    if a.status not in STATUS:fail(422,'Invalid application status')
    if a.status=='Applied' and not a.receipt.strip():fail(422,'Record the actual confirmation or receipt after submitting')
    with db() as c:
        if not c.execute('SELECT id FROM jobs WHERE id=?',(a.job_id,)).fetchone():fail(404,'Unknown job')
        c.execute('BEGIN IMMEDIATE')
        old=c.execute('SELECT * FROM applications LEFT JOIN planning USING(job_id) WHERE job_id=?',(a.job_id,)).fetchone()
        if a.expected_updated is not None and (not old or old['updated']!=a.expected_updated):
            fail(409,'Application changed. Reload before editing.')
        if old and a.status=='Saved' and a.expected_updated is None and old['status']!='Saved':
            fail(409,'Already tracked. Change the stage in Applications.')
        if a.deadline:
            from datetime import date
            try:
                if date.fromisoformat(a.deadline).isoformat()!=a.deadline:raise ValueError
            except ValueError:fail(422,'Use YYYY-MM-DD for the deadline')
        receipt=a.receipt.strip() or (old['receipt'] if old else '')
        c.execute('INSERT INTO applications VALUES(?,?,?,?) ON CONFLICT(job_id) DO UPDATE SET status=excluded.status,receipt=excluded.receipt,updated=excluded.updated',(a.job_id,a.status,receipt,now()))
        if a.notes is not None or a.deadline is not None:
            notes=a.notes if a.notes is not None else (old and old['notes'] or '')
            deadline=a.deadline if a.deadline is not None else (old and old['deadline'] or '')
            c.execute('INSERT OR REPLACE INTO planning VALUES(?,?,?)',(a.job_id,notes,deadline))
        audit(c,'application.status',a.job_id+' '+a.status)
    return {'ok':True}
@app.post('/api/workspace/skip')
def skip_job(x:Skip):
    """Hide a listing from discovery and automatic preparation. Applications are not changed."""
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if x.skipped and not c.execute('SELECT id FROM jobs WHERE id=?',(x.job_id,)).fetchone():fail(404,'Unknown job')
        ids=[i for i in setting(c,'skipped_job_ids',[]) if i!=x.job_id]
        if x.skipped:ids.append(x.job_id)
        put(c,'skipped_job_ids',ids[-5000:])
        audit(c,'job.skipped' if x.skipped else 'job.restored',x.job_id)
    return {'ok':True}
@app.post('/api/workspace/unsave')
def unsave_job(x:Unsave):
    """Undo a save only while nothing else has been recorded against it."""
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        removed=c.execute("""DELETE FROM applications WHERE job_id=? AND status='Saved' AND receipt=''
            AND NOT EXISTS(SELECT 1 FROM planning p WHERE p.job_id=applications.job_id AND (p.notes<>'' OR p.deadline<>''))
            AND (SELECT COUNT(*) FROM transitions t WHERE t.job_id=applications.job_id)<=1
            AND NOT EXISTS(SELECT 1 FROM outreach o WHERE o.job_id=applications.job_id)
            AND NOT EXISTS(SELECT 1 FROM email_applications e WHERE e.job_id=applications.job_id)""",(x.job_id,)).rowcount
        if not removed:fail(409,'This application already has history. Change its stage in Applications.')
        audit(c,'application.unsaved',x.job_id)
    return {'ok':True}
@app.post('/api/workspace/contact')
def contact(x:Contact):
    email=x.email.strip().lower()
    if not re.fullmatch(r'[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+',email) or not safe_url(x.source):fail(422,'Provide a professional email and an HTTPS source URL')
    with db() as c:
        c.execute('INSERT INTO contacts(email,name,company,source) VALUES(?,?,?,?) ON CONFLICT(email) DO UPDATE SET name=excluded.name,company=excluded.company,source=excluded.source',(email,x.name,x.company,x.source))
        audit(c,'contact.saved',email)
    return {'ok':True}
@app.post('/api/workspace/contact/{email}/optout')
def optout(email:str):
    with db() as c:
        c.execute('UPDATE contacts SET optout=1 WHERE email=?',(email.lower(),));c.execute("UPDATE outreach SET status='cancelled' WHERE email=? AND status='draft'",(email.lower(),));audit(c,'contact.optout',email)
    return {'ok':True}
@app.post('/api/workspace/outreach')
def outreach(x:Outreach):
    with db() as c:
        p=setting(c,'profile',Profile().model_dump());contact=c.execute('SELECT * FROM contacts WHERE email=?',(x.email.lower(),)).fetchone();r=c.execute('SELECT data FROM jobs WHERE id=?',(x.job_id,)).fetchone()
        if not p['name'] or not contact or contact['optout'] or not r:fail(422,'Save a candidate name, eligible contact and job first')
        j=loads(r['data'])
        norm=lambda v: re.sub(r'[^a-z0-9]','',v.casefold())
        if norm(contact['company'])!=norm(j['company']):fail(422,'Contact company must match the job board company identifier')
        if c.execute("SELECT id FROM outreach WHERE email=? AND job_id=? AND kind='introduction' AND status NOT IN ('cancelled')",(contact['email'],x.job_id)).fetchone():fail(409,'Introduction already exists for this job and contact')
        d=make_draft(Draft(name=p['name'],company=j['company'],role=j['title'],contact=contact['name'],skills=j.get('matched',[])[:30],evidence=x.evidence))
        i=secrets.token_hex(12)
        c.execute("INSERT INTO outreach(id,email,job_id,subject,body,kind,status,created) VALUES(?,?,?,?,?,'introduction','draft',?)",(i,contact['email'],x.job_id,d['subject'],d['body']+'\n\nIf you would prefer not to receive a follow-up, please let me know.',now()))
        audit(c,'outreach.draft',i)
    return {'id':i}
@app.put('/api/workspace/outreach/{i}')
def edit(i:str,x:EditDraft):
    if '\n' in x.subject or '\r' in x.subject:fail(422,'Invalid subject')
    with db() as c:
        if not c.execute("UPDATE outreach SET subject=?,body=? WHERE id=? AND status='draft'",(x.subject,x.body,i)).rowcount:fail(409,'Draft not editable')
    return {'ok':True}
@app.post('/api/workspace/outreach/{i}/cancel')
def cancel(i:str):
    with db() as c:
        if not c.execute("UPDATE outreach SET status='cancelled' WHERE id=? AND status='draft'",(i,)).rowcount:fail(409,'Only unsent drafts can be cancelled')
        audit(c,'outreach.cancel',i)
    return {'ok':True}
def config():
    cid=os.environ.get('GOOGLE_CLIENT_ID','').strip();secret=os.environ.get('GOOGLE_CLIENT_SECRET','').strip()
    if not cid or not secret:fail(503,'Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in your local environment')
    return cid,secret
@app.post('/api/workspace/google/connect')
def google_connect(remember:bool=False):
    cid,_=config();s=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(64);challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    with GOOGLE_LOCK:
        OAUTH_STATES.clear();OAUTH_STATES[s]=(time.time()+600,verifier,remember)
    return {'url':'https://accounts.google.com/o/oauth2/v2/auth?'+urlencode(dict(client_id=cid,redirect_uri=REDIRECT,response_type='code',scope=' '.join(SCOPES),state=s,access_type='offline',prompt='consent select_account',code_challenge=challenge,code_challenge_method='S256'))}
@app.get('/api/workspace/google/callback')
def google_callback(state:str='',code:str='',error:str=''):
    with GOOGLE_LOCK:entry=OAUTH_STATES.pop(state,None)
    if not entry or time.time()>entry[0] or error or not code:fail(400,'OAuth cancelled or invalid/expired state')
    cid,secret=config()
    try:
        r=requests.post('https://oauth2.googleapis.com/token',data=dict(code=code,client_id=cid,client_secret=secret,redirect_uri=REDIRECT,grant_type='authorization_code',code_verifier=entry[1]),timeout=20);r.raise_for_status();t=r.json()
    except requests.HTTPError as exc:
        response=exc.response
        try: reason=response.json().get('error','unknown') if response is not None else 'unknown'
        except (ValueError,AttributeError): reason='unknown'
        hints={
            'invalid_client':'Check that Client ID and active Client Secret belong to the same Web application OAuth client.',
            'invalid_grant':'Start a fresh connection from Outreach; do not refresh the callback page. Check the exact redirect URI and system clock.',
            'redirect_uri_mismatch':'Check the exact registered redirect URI including port and path.',
            'unauthorized_client':'Check the OAuth client type and configuration.',
            'invalid_request':'Check OAuth client settings and restart the authorization flow.',
            'deleted_client':'Select an active OAuth client.',
            'access_denied':'Check consent and test user settings.',
        }
        safe_reason=reason if isinstance(reason,str) and reason in hints else 'unknown'
        fail(502,'Google authorization exchange failed ('+safe_reason+'). '+hints.get(safe_reason,'Check Google OAuth settings and retry.'))
    except requests.exceptions.SSLError:fail(502,'Google authorization exchange failed (TLS certificate error). Check system clock and trusted network certificates; do not disable TLS verification.')
    except requests.Timeout:fail(502,'Google authorization exchange failed (network timeout). Start a fresh connection.')
    except requests.RequestException:fail(502,'Google authorization exchange failed (network or response error). Check internet connectivity and retry.')
    if not set(SCOPES).issubset(set(t.get('scope','').split())):fail(403,'Required permissions not granted')
    try:
        identity=requests.get(GMAIL+'/profile',headers={'Authorization':'Bearer '+t['access_token']},timeout=15);identity.raise_for_status();account=identity.json()['emailAddress'].casefold()
    except Exception:fail(502,'Could not verify mailbox identity')
    with db() as c:
        old=setting(c,'mailbox','')
        if old and old!=account:fail(409,'Workspace is bound to a different mailbox. Clear workspace before switching accounts.')
        put(c,'mailbox',account)
    with GOOGLE_LOCK:
        TOKEN.clear();TOKEN.update(t,account=account,expires_at=time.time()+int(t.get('expires_in',3600)))
        from vault import store_token, forget_token
        if entry[2]:
            try:store_token(db_path(),cid,account,t.get('refresh_token',''))
            except Exception:
                with db() as c:audit(c,'google.vault.unavailable','Session connected; secure persistence failed')
        else:
            try:forget_token(db_path())
            except Exception:
                with db() as c:audit(c,'google.vault.warning','Could not remove previously remembered token; use Forget saved connection')
    return RedirectResponse('/workspace')
@app.post('/api/workspace/google/disconnect')
def google_disconnect():
    with GOOGLE_LOCK:
        token=TOKEN.get('refresh_token') or TOKEN.get('access_token');TOKEN.clear();OAUTH_STATES.clear()
    from vault import forget_token
    forgotten=True
    try:forget_token(db_path())
    except Exception:forgotten=False
    revoked=None
    if token:
        try:revoked=requests.post('https://oauth2.googleapis.com/revoke',data={'token':token},timeout=15).ok
        except requests.RequestException:revoked=False
    return {'ok':True,'revoked':revoked,'forgotten':forgotten}
def access():
    with GOOGLE_LOCK:
        if not TOKEN.get('access_token'):fail(409,'Connect your own Google account first')
        if time.time()+60>=TOKEN.get('expires_at',0):
            cid,secret=config()
            if not TOKEN.get('refresh_token'):fail(409,'Reconnect Google')
            try:
                r=requests.post('https://oauth2.googleapis.com/token',data=dict(client_id=cid,client_secret=secret,refresh_token=TOKEN['refresh_token'],grant_type='refresh_token'),timeout=15);r.raise_for_status();t=r.json()
            except requests.RequestException:fail(502,'Google token refresh failed; reconnect if necessary')
            TOKEN.update(t,expires_at=time.time()+int(t.get('expires_in',3600)))
        return TOKEN['access_token']
def google(method,url,**kwargs):
    r=requests.request(method,url,headers={'Authorization':'Bearer '+access()},timeout=20,**kwargs)
    r.raise_for_status();return r.json()
def outreach_preflight(c,i,revision=None):
    r=c.execute('SELECT o.*,c.optout FROM outreach o JOIN contacts c ON o.email=c.email WHERE o.id=?',(i,)).fetchone()
    if not r or r['status']!='draft' or r['optout'] or (revision is not None and revision!=digest(r)):
        return r,409,'Draft changed, already sent, or recipient opted out'
    cutoff=(datetime.now(timezone.utc)-timedelta(days=1)).isoformat()
    if c.execute("SELECT COUNT(*) n FROM outreach WHERE status IN ('sending','sent','replied','unknown') AND COALESCE(sent,created)>=?",(cutoff,)).fetchone()['n']>=5:
        return r,429,'Five sends per rolling day maximum'
    cutoff=(datetime.now(timezone.utc)-timedelta(days=7)).isoformat()
    if r['kind']!='reply' and c.execute("SELECT id FROM outreach WHERE email=? AND id<>? AND status IN ('sending','unknown','sent','replied') AND COALESCE(sent,created)>=?",(r['email'],i,cutoff)).fetchone():
        return r,429,'At most one unsolicited email per contact per week'
    if r['kind']=='introduction':
        job=c.execute('SELECT data FROM jobs WHERE id=?',(r['job_id'],)).fetchone()
        if not job:return r,409,'Job record unavailable; review the employer listing'
        flags=fit_warnings(loads(job['data']),setting(c,'profile',{}))
        if flags:return r,409,'Review job fit before sending: '+flags[0]
    if r['kind']=='reply' and (not r['thread'] or not r['message_id']):
        return r,409,'Missing verified inbound reply metadata'
    if r['parent']:
        parent=c.execute('SELECT * FROM outreach WHERE id=?',(r['parent'],)).fetchone()
        if not parent or parent['status']!='sent' or not parent['thread'] or not parent['message_id']:
            return r,409,'Parent email cannot be followed up safely'
    return r,200,'Local checks passed; verify current listing and exact message before approving'

@app.get('/api/workspace/outreach/{i}/preflight')
def check_outreach(i:str):
    with db() as c:
        row,code,message=outreach_preflight(c,i)
        if row is None:fail(404,'Unknown draft')
        return {'ready':code==200 and bool(TOKEN.get('access_token')),'message':message if code!=200 or TOKEN.get('access_token') else 'Connect your own Google account before sending. '+message,'revision':digest(row),'sent':False}

@app.post('/api/workspace/outreach/{i}/send')
def send(i:str,a:Approval):
    if not a.confirm:fail(422,'Explicit approval required')
    access()
    with LOCK,db() as c:
        r,code,message=outreach_preflight(c,i,a.revision)
        if code!=200:fail(code,message)
        msg=EmailMessage();msg['To']=r['email'];msg['Subject']=r['subject'];msg.set_content(r['body'])
        data={}
        if r['kind']=='reply':
            if not r['thread'] or not r['message_id']:fail(409,'Missing verified inbound reply metadata')
            msg['In-Reply-To']=r['message_id'];msg['References']=r['message_id'];data['threadId']=r['thread']
        if r['parent']:
            parent=c.execute('SELECT * FROM outreach WHERE id=?',(r['parent'],)).fetchone()
            if not parent or parent['status']!='sent' or not parent['thread'] or not parent['message_id']:fail(409,'Parent email cannot be followed up safely')
            msg['In-Reply-To']=parent['message_id'];msg['References']=parent['message_id'];data['threadId']=parent['thread']
        data['raw']=base64.urlsafe_b64encode(msg.as_bytes()).decode()
        c.execute("UPDATE outreach SET status='sending',sent=? WHERE id=? AND status='draft'",(now(),i))
        audit(c,'outreach.approved',i)
    try:
        g=google('POST',GMAIL+'/messages/send',json=data)
        if not isinstance(g,dict) or not isinstance(g.get('id'),str) or not g['id'].strip():raise ValueError('Missing Gmail message receipt')
    except Exception:
        with db() as c:c.execute("UPDATE outreach SET status='unknown' WHERE id=?",(i,));audit(c,'outreach.unknown',i)
        fail(502,'Send outcome uncertain; check Sent mail manually. Automatic retry blocked.')
    with db() as c:
        c.execute("UPDATE outreach SET status='sent',thread=?,provider_id=? WHERE id=?",(g.get('threadId'),g.get('id'),i));audit(c,'outreach.sent',i)
    try:
        m=google('GET',GMAIL+'/messages/'+quote(g['id'],safe=''),params={'format':'metadata','metadataHeaders':'Message-ID'})
        mid=next((h['value'] for h in m.get('payload',{}).get('headers',[]) if h['name'].lower()=='message-id'),None)
        if mid:
            with db() as c:c.execute('UPDATE outreach SET message_id=? WHERE id=?',(mid,i))
    except Exception:pass
    return {'ok':True,'provider_id':g.get('id')}
def check_replies():
    access()
    with db() as c:rows=[dict(r) for r in c.execute("SELECT * FROM outreach WHERE status='sent' AND thread IS NOT NULL ORDER BY sent DESC LIMIT 50")]
    count=0;errors=0
    for r in rows:
        try:t=google('GET',GMAIL+'/threads/'+quote(r['thread'],safe=''),params={'format':'metadata','metadataHeaders':['From','Subject','Date','Message-ID']})
        except Exception:errors+=1;continue
        for m in t.get('messages',[]):
            h={v['name'].lower():v['value'] for v in m.get('payload',{}).get('headers',[])}
            if parseaddr(h.get('from',''))[1].casefold()!=r['email'].casefold():continue
            try:date=datetime.fromtimestamp(int(m['internalDate'])/1000,timezone.utc)
            except (KeyError,ValueError,TypeError,OverflowError):continue
            if date<=datetime.fromisoformat(r['sent']):continue
            with db() as c:
                c.execute("UPDATE outreach SET status='replied',reply=? WHERE id=? AND status='sent'",(dumps({'from':h.get('from'),'subject':h.get('subject'),'date':date.isoformat(),'id':m.get('id'),'message_id':h.get('message-id')}),r['id']))
                c.execute("UPDATE outreach SET status='cancelled' WHERE parent=? AND status='draft'",(r['id'],))
                c.execute("UPDATE applications SET status='Recruiter replied',updated=? WHERE job_id=? AND status IN ('Saved','Preparing','Ready for review','Approved for application','Applied')",(now(),r['job_id']))
                audit(c,'outreach.reply',r['id'])
            count+=1;break
    from workflow import check_application_replies
    app_result=check_application_replies()
    return {'replies':count+app_result['replies'],'errors':errors+app_result['errors']}
@app.post('/api/workspace/replies')
def replies():return check_replies()
def followups():
    # No automatic sends. Only one reviewable follow-up per introduction.
    with db() as c:
        p=setting(c,'profile',Profile().model_dump())
        for r in c.execute("SELECT o.*,c.name FROM outreach o JOIN contacts c ON c.email=o.email WHERE o.status='sent' AND o.kind='introduction' AND o.message_id IS NOT NULL AND c.optout=0 AND o.sent<=? AND NOT EXISTS(SELECT 1 FROM outreach f WHERE f.parent=o.id)",((datetime.now(timezone.utc)-timedelta(days=7)).isoformat(),)).fetchall():
            i=secrets.token_hex(12);body=f"Hello {r['name']},\n\nI wanted to follow up on my earlier message regarding an opportunity with your team. I remain interested and would appreciate any update when convenient.\n\nIf you prefer no further messages, please let me know.\n\nBest regards,\n{p['name']}"
            c.execute("INSERT OR IGNORE INTO outreach(id,email,job_id,subject,body,kind,status,created,parent) VALUES(?,?,?,?,?,'followup','draft',?,?)",(i,r['email'],r['job_id'],'Re: '+r['subject'],body,now(),r['id']));audit(c,'followup.draft',i)
@app.post('/api/workspace/followups')
def followup_endpoint():
    # Check for replies before suggesting follow-ups.
    result=check_replies()
    if result['errors']:fail(502,'Some reply checks failed; follow-ups paused')
    followups();return {'ok':True}
@app.post('/api/workspace/interview')
def interview(x:Interview):
    if not x.confirm or x.start.tzinfo is None or x.end.tzinfo is None or x.end<=x.start or x.start<=datetime.now(timezone.utc):fail(422,'Confirm a future interview time with explicit timezone and valid duration')
    access()
    i=secrets.token_hex(16)
    with db() as c:c.execute('INSERT INTO interviews(id,title,start,end,status) VALUES(?,?,?,?,?)',(i,x.title,x.start.isoformat(),x.end.isoformat(),'creating'));audit(c,'calendar.approved',i)
    try:g=google('POST',CAL,json={'id':i,'summary':x.title,'start':{'dateTime':x.start.isoformat()},'end':{'dateTime':x.end.isoformat()}},params={'sendUpdates':'none'})
    except Exception:
        with db() as c:c.execute("UPDATE interviews SET status='unknown' WHERE id=?",(i,))
        fail(502,'Calendar outcome uncertain; check your calendar before trying again')
    with db() as c:c.execute("UPDATE interviews SET status='created',provider_id=?,link=? WHERE id=?",(g.get('id'),safe_url(g.get('htmlLink')),i));audit(c,'calendar.created',i)
    return {'ok':True,'link':safe_url(g.get('htmlLink'))}
@app.post('/api/workspace/clear')
def clear(a:Approval):
    if not a.confirm:fail(422,'Confirm deletion')
    if not SCAN_LOCK.acquire(False):fail(409,'Cancel the running scan before deleting workspace data')
    try:
        with db() as c:
            for table in ('outreach','contacts','applications','email_applications','jobs','interviews','private_library','audit','settings'):c.execute('DELETE FROM '+table)
        google_disconnect();return {'ok':True}
    finally:SCAN_LOCK.release()
def auto_restore():
    # Only restore a previously consented refresh token in explicitly opted-in private-server mode.
    if os.environ.get('CAREERPILOT_AUTO_RESTORE')=='1' and (os.environ.get('CAREERPILOT_VAULT_KEY_FILE') or tenancy.multi_user()):
        try:
            from vault import load_token
            from workflow import restore_google
            if load_token(db_path()):restore_google(Approval(confirm=True))
        except Exception:
            with db() as c:audit(c,'google.restore.unavailable','Reconnect Google manually if needed')
def worker():
    if tenancy.multi_user():
        import accounts
        return accounts.worker_loop(STOP)
    auto_restore()
    while not STOP.wait(60):
        try:scheduled_tick()
        except Exception as e:
            with db() as c:audit(c,'worker.error',type(e).__name__)

def scheduled_tick():
    """Scan and reply polling are independent; failures are bounded by retry windows."""
    from library_store import purge
    with db() as c:
        purge(c)
        p=Profile.model_validate(setting(c,'profile',{})).model_dump()
        s=setting(c,'scan',{})
        checkpoint=setting(c,'scan_checkpoint',{})
        last_attempt=setting(c,'scheduled_scan_attempt',0)
    if not p['scheduled']:return
    current=time.time()
    if p['boards'] and not SCAN_LOCK.locked():
        try:
            last=datetime.fromisoformat(s['at']) if s.get('at') else None
            due=last is None or datetime.now(timezone.utc)-last>=timedelta(hours=p['interval_hours'])
            if s.get('status')=='failed':due=last is None or datetime.now(timezone.utc)-last>=timedelta(minutes=15)
            if checkpoint.get('status') in ('running','interrupted'):due=True
            if due and current-last_attempt>=900:
                with db() as c:put(c,'scheduled_scan_attempt',current)
                scan()
        except Exception as e:
            with db() as c:audit(c,'worker.scan.error',type(e).__name__)
    if TOKEN.get('access_token'):
        with db() as c:last_reply=setting(c,'last_reply_check',0)
        if current-last_reply>=3600:
            with db() as c:put(c,'last_reply_check',current)
            try:
                result=check_replies()
                if not result['errors']:followups()
                with db() as c:put(c,'scheduled_reply_result',{'at':now(),'replies':result['replies'],'errors':result['errors']})
            except Exception as e:
                with db() as c:
                    put(c,'scheduled_reply_result',{'at':now(),'error':type(e).__name__})
                    audit(c,'worker.reply.error',type(e).__name__)

@app.get('/api/workspace/automation-status')
def automation_status():
    with db() as c:
        p=Profile.model_validate(setting(c,'profile',{}))
        s=setting(c,'scan',{})
        reply=setting(c,'scheduled_reply_result',{})
        checkpoint=setting(c,'scan_checkpoint',{})
    if checkpoint.get('status')=='running' and not SCAN_LOCK.locked():checkpoint={**checkpoint,'status':'interrupted'}
    return {'scan_checkpoint':checkpoint,'scheduled':p.scheduled,'auto_prepare':p.auto_prepare,'interval_hours':p.interval_hours,
            'scan_running':SCAN_PROGRESS['running'],'last_scan':s.get('at'),'last_scan_status':s.get('status','unknown'),
            'responding_boards':s.get('boards_succeeded'),'attempted_boards':s.get('boards_attempted'),
            'last_scheduled_reply_check':reply,'google_connected':bool(TOKEN.get('access_token')),
            'note':'Server must stay online. Scheduled tasks only scan, check replies and prepare drafts; no sending or submission.'}
@app.on_event('startup')
def start():
    if tenancy.multi_user():
        import accounts
        accounts.startup()
    STOP.clear();threading.Thread(target=worker,name='careerpilot-worker',daemon=True).start()
@app.on_event('shutdown')
def shutdown():STOP.set()


@app.post('/api/workspace/google/self-test')
def google_self_test(a:Approval):
    """Send a fixed test email only to the authenticated mailbox, after approval."""
    if not a.confirm:fail(422,'Explicit approval required')
    with GOOGLE_LOCK:
        access()
        account=TOKEN.get('account','')
        if not re.fullmatch(r'[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+',account):fail(409,'Reconnect Google to verify mailbox identity')
        with db() as c:
            if time.time()-setting(c,'self_test_last_attempt',0)<60:fail(429,'Wait 60 seconds before another self-test')
            put(c,'self_test_last_attempt',time.time())
            audit(c,'google.self_test.approved','Self-addressed diagnostic')
        msg=EmailMessage()
        msg['To']=account
        msg['Subject']='CareerPilot AI — Gmail connection test'
        msg.set_content('This is a self-addressed diagnostic email from your local CareerPilot workspace. No job application or recruiter outreach was sent.')
        try:
            result=google('POST',GMAIL+'/messages/send',json={'raw':base64.urlsafe_b64encode(msg.as_bytes()).decode()})
            if not result.get('id'):raise ValueError('Missing Gmail receipt')
        except Exception:
            with db() as c:audit(c,'google.self_test.unknown','Check Sent mail before retrying')
            fail(502,'Test outcome uncertain or failed. Check Gmail Sent before retrying.')
        with db() as c:audit(c,'google.self_test.sent','Gmail returned a message ID')
        return {'ok':True,'message_id':result['id'],'recipient':account}



@app.post('/api/workspace/google/calendar-self-test')
def calendar_self_test(a:Approval):
    """Explicitly authorized create/read/delete of one private, transparent test event."""
    if not a.confirm:fail(422,'Confirm the temporary private calendar event test')
    with GOOGLE_LOCK:
        access()
        with db() as c:
            previous=setting(c,'calendar_self_test_pending','')
            if previous:fail(409,'Prior test outcome uncertain. Check your calendar for the test event; use cleanup first.')
            if time.time()-setting(c,'calendar_self_test_last',0)<60:fail(429,'Wait at least 60 seconds before another test')
            event_id=secrets.token_hex(16)
            put(c,'calendar_self_test_pending',event_id);put(c,'calendar_self_test_last',time.time());audit(c,'calendar.test.approved',event_id)
        begin=datetime.now(timezone.utc)+timedelta(hours=1)
        event={'id':event_id,'summary':'CareerPilot diagnostic — temporary test','start':{'dateTime':begin.isoformat()},'end':{'dateTime':(begin+timedelta(minutes=5)).isoformat()},'visibility':'private','transparency':'transparent','reminders':{'useDefault':False},'extendedProperties':{'private':{'careerpilotDiagnostic':'1'}}}
        url=CAL+'/'+event_id
        try:
            created=google('POST',CAL,json=event,params={'sendUpdates':'none'})
            verified=google('GET',url)
            if created.get('id')!=event_id or verified.get('id')!=event_id or verified.get('extendedProperties',{}).get('private',{}).get('careerpilotDiagnostic')!='1':raise ValueError('Unverified test event')
            response=requests.delete(url,headers={'Authorization':'Bearer '+access()},params={'sendUpdates':'none'},timeout=20)
            if response.status_code!=204:raise ValueError('Unconfirmed cleanup')
        except Exception:
            with db() as c:audit(c,'calendar.test.uncertain',event_id)
            fail(502,'Calendar test or cleanup unconfirmed. Use Cleanup test event or inspect your own calendar. Do not repeat creation.')
        with db() as c:
            put(c,'calendar_self_test_pending','');put(c,'calendar_self_test_verified',now());audit(c,'calendar.test.verified',event_id)
        return {'ok':True,'created':True,'read':True,'deleted':True}

@app.post('/api/workspace/google/calendar-test-cleanup')
def calendar_test_cleanup(a:Approval):
    if not a.confirm:fail(422,'Confirm cleanup of the previously created diagnostic event only')
    with GOOGLE_LOCK:
        access()
        with db() as c:event_id=setting(c,'calendar_self_test_pending','')
        if not event_id:return {'ok':True,'note':'No pending diagnostic'}
        url=CAL+'/'+event_id
        try:
            response=requests.get(url,headers={'Authorization':'Bearer '+access()},timeout=20)
            if response.status_code not in (404,410):
                response.raise_for_status();event=response.json()
                if event.get('id')!=event_id or event.get('extendedProperties',{}).get('private',{}).get('careerpilotDiagnostic')!='1':fail(409,'Event identity not confirmed; inspect Calendar manually')
                response=requests.delete(url,headers={'Authorization':'Bearer '+access()},params={'sendUpdates':'none'},timeout=20)
                if response.status_code not in (204,404,410):raise ValueError('Unconfirmed cleanup')
        except HTTPException:raise
        except Exception:fail(502,'Cleanup unconfirmed; inspect Calendar manually')
        with db() as c:put(c,'calendar_self_test_pending','');audit(c,'calendar.test.cleanup',event_id)
        return {'ok':True,'note':'Diagnostic absent or removed'}

import advanced  # register advanced routes
import discovery  # register discovery and shortlist routes
import workflow  # register review automation and secure restore
import forms  # register read-only application preparation
import coach  # register interview practice and action center
import intelligence  # register evidence and outcome analysis
import library_store  # opt-in encrypted resume text and coaching metrics
import pipeline_page  # bounded read-only application list
import accounts  # opt-in invited accounts with separate databases
