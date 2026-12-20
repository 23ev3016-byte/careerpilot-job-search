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
from app import app, Search, jobs as search_jobs, Draft, draft as make_draft, safe_url

ROOT=Path(__file__).resolve().parent
DB=Path(os.environ.get('CAREERPILOT_DB',str(ROOT/'data'/'workspace.sqlite3')))
LOCK=threading.Lock()
SCAN_LOCK=threading.Lock()
GOOGLE_LOCK=threading.RLock()
STOP=threading.Event()
TOKEN={}
OAUTH_STATES={}
SCOPES=['https://www.googleapis.com/auth/gmail.send','https://www.googleapis.com/auth/gmail.readonly','https://www.googleapis.com/auth/calendar.events']
REDIRECT=os.environ.get('CAREERPILOT_GOOGLE_REDIRECT','http://127.0.0.1:8000/api/workspace/google/callback')
GMAIL='https://gmail.googleapis.com/gmail/v1/users/me'
CAL='https://www.googleapis.com/calendar/v3/calendars/primary/events'
STATUS=['Saved','Approved for application','Applied','Recruiter replied','Interview','Offer','Rejected','Withdrawn']
def now(): return datetime.now(timezone.utc).isoformat()
def fail(code,message): raise HTTPException(code,message)
def dumps(x): return json.dumps(x,ensure_ascii=False)
def loads(x): return json.loads(x)
@contextmanager
def db():
    DB.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row
    try:
        c.execute('PRAGMA foreign_keys=ON')
        c.executescript("""
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,data TEXT NOT NULL,seen TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS applications(job_id TEXT PRIMARY KEY,status TEXT NOT NULL,receipt TEXT NOT NULL DEFAULT '',updated TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS contacts(email TEXT PRIMARY KEY,name TEXT NOT NULL,company TEXT NOT NULL,source TEXT NOT NULL,optout INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS outreach(id TEXT PRIMARY KEY,email TEXT NOT NULL REFERENCES contacts(email),job_id TEXT,subject TEXT NOT NULL,body TEXT NOT NULL,kind TEXT NOT NULL,status TEXT NOT NULL,created TEXT NOT NULL,sent TEXT,thread TEXT,message_id TEXT,parent TEXT UNIQUE,reply TEXT,provider_id TEXT);
        CREATE TABLE IF NOT EXISTS interviews(id TEXT PRIMARY KEY,title TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,status TEXT NOT NULL,provider_id TEXT,link TEXT);
        CREATE TABLE IF NOT EXISTS email_applications(job_id TEXT PRIMARY KEY,recipient TEXT NOT NULL,status TEXT NOT NULL,created TEXT NOT NULL,provider_id TEXT);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,at TEXT NOT NULL,action TEXT NOT NULL,detail TEXT NOT NULL);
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
    role:str=Field(default='',max_length=150)
    location:str=Field(default='',max_length=150)
    boards:list[str]=Field(default_factory=list,max_length=8)
    min_monthly_inr:int=Field(default=0,ge=0,le=10000000)
    level:str=Field(default='any',pattern='^(any|intern|entry)$')
    scheduled:bool=False
    interval_hours:int=Field(default=6,ge=1,le=168)
    evidence:str=Field(default='',max_length=3000)
class Application(BaseModel):
    job_id:str
    status:str
    receipt:str=Field(default='',max_length=500)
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
def experience_minimum(description):
    # Explicit numeric minimums only; a heuristic, not verified eligibility.
    values=[]
    for m in re.finditer(r'\b(\d{1,2})\s*(?:[-–]\s*\d{1,2})?\s*\+?\s*(?:years?|yrs?)\s+(?:(?:of|relevant|professional|work|industry|hands-on|prior)\s+){0,4}experience\b',description,re.I):
        before=description[max(0,m.start()-35):m.start()].lower()
        if re.search(r'\b(?:preferred|nice to have|up to)\s*[:\-]?\s*
    t=title.casefold()
    if re.search(r'\b(?:senior|sr\.?|staff|principal|lead|manager|director|head|architect|specialist\s+iii|engineer\s+(?:iii|iv|v))\b',t):return 'experienced'
    if re.search(r'\b(intern|internship|trainee|apprentice)\b',t):return 'intern'
    if re.search(r'\b(junior|graduate|entry.level|associate|new grad|fresher)\b',t):return 'entry'
    return 'unknown'
def enrich(j,p):
    j=dict(j);j['salary']=salary_monthly(j.get('description',''));j['level_hint']=level_hint(j['title'],j.get('description',''))
    j['experience_minimum']=experience_minimum(j.get('description',''))
    years=j['experience_minimum']
    if j['level_hint']=='unknown' and years is not None and years>=2:j['level_hint']='experienced'
    if p['min_monthly_inr'] and (not j['salary'] or j['salary']['min']<p['min_monthly_inr']):return None
    if p['level']!='any' and (j['level_hint']!=p['level'] or (years is not None and years>=2)):return None
    # A single matching keyword cannot justify a perfect score; cap sparse evidence.
    n=len(j.get('matched',[]))+len(j.get('missing',[]))
    score=j.get('score')
    if score is not None:
        cap=55 if n<=1 else 75 if n<=3 else 95
        if j['level_hint']=='unknown':cap=min(cap,80)
        if j['level_hint']=='experienced' and p['level']=='any':cap=min(cap,65)
        j['score']=min(score,cap)
    return j
@app.middleware('http')
async def local_guard(request:Request,call_next):
    # This is a desktop-style local service, not a public multi-tenant deployment.
    if request.url.hostname not in ('127.0.0.1','localhost','testserver'):
        return JSONResponse({'detail':'Local workspace only'},403)
    if request.url.path.startswith('/api/workspace') and request.method not in ('GET','HEAD','OPTIONS'):
        origin=request.headers.get('origin')
        if request.headers.get('x-careerpilot')!='local' or (origin and origin!=str(request.base_url).rstrip('/')):
            return JSONResponse({'detail':'Local same-origin request required'},403)
    response=await call_next(request)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['X-Frame-Options']='DENY'
    if request.url.path.startswith('/api/workspace'):response.headers['Cache-Control']='no-store'
    return response
@app.get('/workspace')
def workspace():return FileResponse(ROOT/'static'/'workspace.html')
@app.get('/api/workspace')
def state():
    with db() as c:
        p=setting(c,'profile',Profile().model_dump())
        js=[]
        for r in c.execute('SELECT data,seen,active FROM jobs ORDER BY seen DESC'):
            j=loads(r['data']);j.update(seen=r['seen'],active=bool(r['active']));js.append(j)
        out=[]
        for r in c.execute('SELECT * FROM outreach ORDER BY created DESC LIMIT 200'):
            j=dict(r);j['revision']=digest(j);out.append(j)
        return {'profile':p,'jobs':js,'latest_job_ids':setting(c,'latest_job_ids',[]),'applications':[dict(r) for r in c.execute('SELECT * FROM applications ORDER BY updated DESC')],'contacts':[dict(r) for r in c.execute('SELECT * FROM contacts ORDER BY email')],'outreach':out,'interviews':[dict(r) for r in c.execute('SELECT * FROM interviews ORDER BY start DESC')],'audit':[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 80')],'scan':setting(c,'scan',{}),'email_applications':[dict(r) for r in c.execute('SELECT * FROM email_applications ORDER BY created DESC')],'google_account':TOKEN.get('account',''),'google':bool(TOKEN.get('access_token')),'google_configured':bool(os.environ.get('GOOGLE_CLIENT_ID') and os.environ.get('GOOGLE_CLIENT_SECRET'))}
@app.put('/api/workspace/profile')
def profile(p:Profile):
    for b in p.boards:
        if not re.fullmatch(r'(greenhouse|lever):[a-z0-9][a-z0-9_-]{0,79}',b):fail(422,'Invalid public ATS board: '+b)
    with db() as c:
        old=setting(c,'profile',Profile().model_dump())
        if old!=p.model_dump():put(c,'latest_job_ids',[])
        put(c,'profile',p.model_dump());audit(c,'profile.saved','Preferences saved; scheduling '+str(p.scheduled))
    return {'ok':True}
def scan():
    if not SCAN_LOCK.acquire(False):fail(409,'Scan already running')
    try:
        with db() as c:p=setting(c,'profile',Profile().model_dump())
        if not p['boards']:fail(422,'Add at least one company board')
        # Preserve complete successful results from provider; do not mark jobs closed from truncated rankings.
        result=search_jobs(Search(boards=p['boards'],skills=p['skills'],role=p['role'],location=p['location'],limit=8000))
        eligible=[x for j in result['jobs'] if (x:=enrich(j,p)) is not None]
        eligible.sort(key=lambda j:j['score'] if j.get('score') is not None else -1,reverse=True)
        items=eligible[:100]
        with db() as c:
            if setting(c,'profile',Profile().model_dump())!=p:fail(409,'Settings changed during scan; run again')
            put(c,'latest_job_ids',[j['id'] for j in items])
            for j in items:
                c.execute('INSERT INTO jobs(id,data,seen,active) VALUES(?,?,?,1) ON CONFLICT(id) DO UPDATE SET data=excluded.data,seen=excluded.seen,active=1',(j['id'],dumps(j),now()))
            report={'at':now(),'fetched':result['fetched'],'matched':len(items),'eligible_matches':len(eligible),'errors':result['errors'],'note':'Latest scan only; top 100 after eligibility filters. Historical saved applications remain available. Listings are not guaranteed open.'}
            put(c,'scan',report);audit(c,'jobs.scan',f"{len(items)} matches; {len(result['errors'])} provider errors")
        return report
    finally:SCAN_LOCK.release()
@app.post('/api/workspace/scan')
def scan_endpoint():return scan()
@app.post('/api/workspace/application')
def application(a:Application):
    if a.status not in STATUS:fail(422,'Invalid application status')
    if a.status=='Applied' and not a.receipt.strip():fail(422,'Record the actual confirmation or receipt after submitting')
    with db() as c:
        if not c.execute('SELECT id FROM jobs WHERE id=?',(a.job_id,)).fetchone():fail(404,'Unknown job')
        old=c.execute('SELECT receipt FROM applications WHERE job_id=?',(a.job_id,)).fetchone()
        receipt=a.receipt.strip() or (old['receipt'] if old else '')
        c.execute('INSERT INTO applications VALUES(?,?,?,?) ON CONFLICT(job_id) DO UPDATE SET status=excluded.status,receipt=excluded.receipt,updated=excluded.updated',(a.job_id,a.status,receipt,now()))
        audit(c,'application.status',a.job_id+' '+a.status)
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
    cid=os.environ.get('GOOGLE_CLIENT_ID');secret=os.environ.get('GOOGLE_CLIENT_SECRET')
    if not cid or not secret:fail(503,'Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in your local environment')
    return cid,secret
@app.post('/api/workspace/google/connect')
def google_connect():
    cid,_=config();s=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(64);challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    with GOOGLE_LOCK:
        OAUTH_STATES.clear();OAUTH_STATES[s]=(time.time()+600,verifier)
    return {'url':'https://accounts.google.com/o/oauth2/v2/auth?'+urlencode(dict(client_id=cid,redirect_uri=REDIRECT,response_type='code',scope=' '.join(SCOPES),state=s,access_type='offline',prompt='consent select_account',code_challenge=challenge,code_challenge_method='S256'))}
@app.get('/api/workspace/google/callback')
def google_callback(state:str='',code:str='',error:str=''):
    with GOOGLE_LOCK:entry=OAUTH_STATES.pop(state,None)
    if not entry or time.time()>entry[0] or error or not code:fail(400,'OAuth cancelled or invalid/expired state')
    cid,secret=config()
    try:
        r=requests.post('https://oauth2.googleapis.com/token',data=dict(code=code,client_id=cid,client_secret=secret,redirect_uri=REDIRECT,grant_type='authorization_code',code_verifier=entry[1]),timeout=20);r.raise_for_status();t=r.json()
    except requests.RequestException:fail(502,'Google authorization exchange failed')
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
    return RedirectResponse('/workspace')
@app.post('/api/workspace/google/disconnect')
def google_disconnect():
    with GOOGLE_LOCK:
        token=TOKEN.get('refresh_token') or TOKEN.get('access_token');TOKEN.clear();OAUTH_STATES.clear()
    revoked=None
    if token:
        try:revoked=requests.post('https://oauth2.googleapis.com/revoke',data={'token':token},timeout=15).ok
        except requests.RequestException:revoked=False
    return {'ok':True,'revoked':revoked}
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
@app.post('/api/workspace/outreach/{i}/send')
def send(i:str,a:Approval):
    if not a.confirm:fail(422,'Explicit approval required')
    access()
    with LOCK,db() as c:
        r=c.execute('SELECT o.*,c.optout FROM outreach o JOIN contacts c ON o.email=c.email WHERE o.id=?',(i,)).fetchone()
        if not r or r['status']!='draft' or r['optout'] or a.revision!=digest(r):fail(409,'Draft changed, already sent, or recipient opted out')
        if c.execute("SELECT COUNT(*) n FROM outreach WHERE status IN ('sending','sent','replied','unknown') AND COALESCE(sent,created)>=?",((datetime.now(timezone.utc)-timedelta(days=1)).isoformat(),)).fetchone()['n']>=5:fail(429,'Five sends per rolling day maximum')
        if r['kind']!='reply' and c.execute("SELECT id FROM outreach WHERE email=? AND id<>? AND status IN ('sending','unknown','sent','replied') AND COALESCE(sent,created)>=?",(r['email'],i,(datetime.now(timezone.utc)-timedelta(days=7)).isoformat())).fetchone():fail(429,'At most one unsolicited email per contact per week')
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
                c.execute("UPDATE applications SET status='Recruiter replied',updated=? WHERE job_id=? AND status IN ('Saved','Approved for application','Applied')",(now(),r['job_id']))
                audit(c,'outreach.reply',r['id'])
            count+=1;break
    return {'replies':count,'errors':errors}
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
    with db() as c:
        for table in ('outreach','contacts','applications','email_applications','jobs','interviews','audit','settings'):c.execute('DELETE FROM '+table)
    google_disconnect();return {'ok':True}
def worker():
    while not STOP.wait(60):
        try:
            with db() as c:p=setting(c,'profile',Profile().model_dump());s=setting(c,'scan',{})
            if p['scheduled'] and p['boards']:
                last=datetime.fromisoformat(s['at']) if s.get('at') else None
                if last is None or datetime.now(timezone.utc)-last>=timedelta(hours=p['interval_hours']):scan()
                if TOKEN.get('access_token'):
                    with db() as c:last=setting(c,'last_reply_check',0)
                    if time.time()-last>=3600:
                        r=check_replies()
                        if not r['errors']:followups()
                        with db() as c:put(c,'last_reply_check',time.time())
        except Exception as e:
            with db() as c:audit(c,'worker.error',type(e).__name__)
@app.on_event('startup')
def start():
    STOP.clear();threading.Thread(target=worker,name='careerpilot-worker',daemon=True).start()
@app.on_event('shutdown')
def shutdown():STOP.set()

import advanced  # register advanced routes
,before):continue
        values.append(int(m.group(1)))
    return max(values) if values else None

def level_hint(title,description):
    t=title.casefold()
    if re.search(r'\b(intern|internship|trainee|apprentice)\b',t):return 'intern'
    if re.search(r'\b(junior|graduate|entry.level|associate|new grad|fresher)\b',t):return 'entry'
    return 'unknown'
def enrich(j,p):
    j=dict(j);j['salary']=salary_monthly(j.get('description',''));j['level_hint']=level_hint(j['title'],j.get('description',''))
    if p['min_monthly_inr'] and (not j['salary'] or j['salary']['min']<p['min_monthly_inr']):return None
    if p['level']!='any' and j['level_hint']!=p['level']:return None
    return j
@app.middleware('http')
async def local_guard(request:Request,call_next):
    # This is a desktop-style local service, not a public multi-tenant deployment.
    if request.url.hostname not in ('127.0.0.1','localhost','testserver'):
        return JSONResponse({'detail':'Local workspace only'},403)
    if request.url.path.startswith('/api/workspace') and request.method not in ('GET','HEAD','OPTIONS'):
        origin=request.headers.get('origin')
        if request.headers.get('x-careerpilot')!='local' or (origin and origin!=str(request.base_url).rstrip('/')):
            return JSONResponse({'detail':'Local same-origin request required'},403)
    response=await call_next(request)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['X-Frame-Options']='DENY'
    if request.url.path.startswith('/api/workspace'):response.headers['Cache-Control']='no-store'
    return response
@app.get('/workspace')
def workspace():return FileResponse(ROOT/'static'/'workspace.html')
@app.get('/api/workspace')
def state():
    with db() as c:
        p=setting(c,'profile',Profile().model_dump())
        js=[]
        for r in c.execute('SELECT data,seen,active FROM jobs ORDER BY seen DESC LIMIT 500'):
            j=loads(r['data']);j.update(seen=r['seen'],active=bool(r['active']));js.append(j)
        out=[]
        for r in c.execute('SELECT * FROM outreach ORDER BY created DESC LIMIT 200'):
            j=dict(r);j['revision']=digest(j);out.append(j)
        return {'profile':p,'jobs':js,'applications':[dict(r) for r in c.execute('SELECT * FROM applications ORDER BY updated DESC')],'contacts':[dict(r) for r in c.execute('SELECT * FROM contacts ORDER BY email')],'outreach':out,'interviews':[dict(r) for r in c.execute('SELECT * FROM interviews ORDER BY start DESC')],'audit':[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 80')],'scan':setting(c,'scan',{}),'email_applications':[dict(r) for r in c.execute('SELECT * FROM email_applications ORDER BY created DESC')],'google_account':TOKEN.get('account',''),'google':bool(TOKEN.get('access_token')),'google_configured':bool(os.environ.get('GOOGLE_CLIENT_ID') and os.environ.get('GOOGLE_CLIENT_SECRET'))}
@app.put('/api/workspace/profile')
def profile(p:Profile):
    for b in p.boards:
        if not re.fullmatch(r'(greenhouse|lever):[a-z0-9][a-z0-9_-]{0,79}',b):fail(422,'Invalid public ATS board: '+b)
    with db() as c:put(c,'profile',p.model_dump());audit(c,'profile.saved','Preferences saved; scheduling '+str(p.scheduled))
    return {'ok':True}
def scan():
    if not SCAN_LOCK.acquire(False):fail(409,'Scan already running')
    try:
        with db() as c:p=setting(c,'profile',Profile().model_dump())
        if not p['boards']:fail(422,'Add at least one company board')
        # Preserve complete successful results from provider; do not mark jobs closed from truncated rankings.
        result=search_jobs(Search(boards=p['boards'],skills=p['skills'],role=p['role'],location=p['location']))
        items=[x for j in result['jobs'] if (x:=enrich(j,p)) is not None]
        with db() as c:
            for j in items:
                c.execute('INSERT INTO jobs(id,data,seen,active) VALUES(?,?,?,1) ON CONFLICT(id) DO UPDATE SET data=excluded.data,seen=excluded.seen,active=1',(j['id'],dumps(j),now()))
            report={'at':now(),'fetched':result['fetched'],'matched':len(items),'errors':result['errors'],'note':'Stored results are last-seen listings, not proof a vacancy is still open. Filtered top 100 per scan.'}
            put(c,'scan',report);audit(c,'jobs.scan',f"{len(items)} matches; {len(result['errors'])} provider errors")
        return report
    finally:SCAN_LOCK.release()
@app.post('/api/workspace/scan')
def scan_endpoint():return scan()
@app.post('/api/workspace/application')
def application(a:Application):
    if a.status not in STATUS:fail(422,'Invalid application status')
    if a.status=='Applied' and not a.receipt.strip():fail(422,'Record the actual confirmation or receipt after submitting')
    with db() as c:
        if not c.execute('SELECT id FROM jobs WHERE id=?',(a.job_id,)).fetchone():fail(404,'Unknown job')
        old=c.execute('SELECT receipt FROM applications WHERE job_id=?',(a.job_id,)).fetchone()
        receipt=a.receipt.strip() or (old['receipt'] if old else '')
        c.execute('INSERT INTO applications VALUES(?,?,?,?) ON CONFLICT(job_id) DO UPDATE SET status=excluded.status,receipt=excluded.receipt,updated=excluded.updated',(a.job_id,a.status,receipt,now()))
        audit(c,'application.status',a.job_id+' '+a.status)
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
    cid=os.environ.get('GOOGLE_CLIENT_ID');secret=os.environ.get('GOOGLE_CLIENT_SECRET')
    if not cid or not secret:fail(503,'Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in your local environment')
    return cid,secret
@app.post('/api/workspace/google/connect')
def google_connect():
    cid,_=config();s=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(64);challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    with GOOGLE_LOCK:
        OAUTH_STATES.clear();OAUTH_STATES[s]=(time.time()+600,verifier)
    return {'url':'https://accounts.google.com/o/oauth2/v2/auth?'+urlencode(dict(client_id=cid,redirect_uri=REDIRECT,response_type='code',scope=' '.join(SCOPES),state=s,access_type='offline',prompt='consent select_account',code_challenge=challenge,code_challenge_method='S256'))}
@app.get('/api/workspace/google/callback')
def google_callback(state:str='',code:str='',error:str=''):
    with GOOGLE_LOCK:entry=OAUTH_STATES.pop(state,None)
    if not entry or time.time()>entry[0] or error or not code:fail(400,'OAuth cancelled or invalid/expired state')
    cid,secret=config()
    try:
        r=requests.post('https://oauth2.googleapis.com/token',data=dict(code=code,client_id=cid,client_secret=secret,redirect_uri=REDIRECT,grant_type='authorization_code',code_verifier=entry[1]),timeout=20);r.raise_for_status();t=r.json()
    except requests.RequestException:fail(502,'Google authorization exchange failed')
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
    return RedirectResponse('/workspace')
@app.post('/api/workspace/google/disconnect')
def google_disconnect():
    with GOOGLE_LOCK:
        token=TOKEN.get('refresh_token') or TOKEN.get('access_token');TOKEN.clear();OAUTH_STATES.clear()
    revoked=None
    if token:
        try:revoked=requests.post('https://oauth2.googleapis.com/revoke',data={'token':token},timeout=15).ok
        except requests.RequestException:revoked=False
    return {'ok':True,'revoked':revoked}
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
@app.post('/api/workspace/outreach/{i}/send')
def send(i:str,a:Approval):
    if not a.confirm:fail(422,'Explicit approval required')
    access()
    with LOCK,db() as c:
        r=c.execute('SELECT o.*,c.optout FROM outreach o JOIN contacts c ON o.email=c.email WHERE o.id=?',(i,)).fetchone()
        if not r or r['status']!='draft' or r['optout'] or a.revision!=digest(r):fail(409,'Draft changed, already sent, or recipient opted out')
        if c.execute("SELECT COUNT(*) n FROM outreach WHERE status IN ('sending','sent','replied','unknown') AND COALESCE(sent,created)>=?",((datetime.now(timezone.utc)-timedelta(days=1)).isoformat(),)).fetchone()['n']>=5:fail(429,'Five sends per rolling day maximum')
        if r['kind']!='reply' and c.execute("SELECT id FROM outreach WHERE email=? AND id<>? AND status IN ('sending','unknown','sent','replied') AND COALESCE(sent,created)>=?",(r['email'],i,(datetime.now(timezone.utc)-timedelta(days=7)).isoformat())).fetchone():fail(429,'At most one unsolicited email per contact per week')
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
                c.execute("UPDATE applications SET status='Recruiter replied',updated=? WHERE job_id=? AND status IN ('Saved','Approved for application','Applied')",(now(),r['job_id']))
                audit(c,'outreach.reply',r['id'])
            count+=1;break
    return {'replies':count,'errors':errors}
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
    with db() as c:
        for table in ('outreach','contacts','applications','email_applications','jobs','interviews','audit','settings'):c.execute('DELETE FROM '+table)
    google_disconnect();return {'ok':True}
def worker():
    while not STOP.wait(60):
        try:
            with db() as c:p=setting(c,'profile',Profile().model_dump());s=setting(c,'scan',{})
            if p['scheduled'] and p['boards']:
                last=datetime.fromisoformat(s['at']) if s.get('at') else None
                if last is None or datetime.now(timezone.utc)-last>=timedelta(hours=p['interval_hours']):scan()
                if TOKEN.get('access_token'):
                    with db() as c:last=setting(c,'last_reply_check',0)
                    if time.time()-last>=3600:
                        r=check_replies()
                        if not r['errors']:followups()
                        with db() as c:put(c,'last_reply_check',time.time())
        except Exception as e:
            with db() as c:audit(c,'worker.error',type(e).__name__)
@app.on_event('startup')
def start():
    STOP.clear();threading.Thread(target=worker,name='careerpilot-worker',daemon=True).start()
@app.on_event('shutdown')
def shutdown():STOP.set()

import advanced  # register advanced routes
