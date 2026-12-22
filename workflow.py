"""Review-only automation: no outbound actions or application submissions."""
import re,time
import requests
from fastapi import HTTPException
import workspace as w
import vault
from advanced import preview

def prepare_review():
    with w.db() as c:
        if not w.review_scan_ready(c):return {'saved':0,'drafts':0,'sent':0,'submitted':0,'error':'Run a successful scan before preparing a new review queue.'}
        p=w.Profile.model_validate(w.setting(c,'profile',{})).model_dump()
        jobs=w.latest_jobs(c)
        jobs=[j for j in jobs if (j.get('score') or 0)>=max(50,p['minimum_match']) and j.get('graduation_hint',{}).get('status')!='review' and not w.fit_warnings(j,p)]
        jobs.sort(key=w.opportunity_order)
        saved=0;drafts=0;used=set()
        for j in jobs[:10]:
            c.execute("INSERT OR IGNORE INTO applications(job_id,status,receipt,updated) VALUES(?,'Saved','',?)",(j['id'],w.now()))
            saved+=c.execute('SELECT changes()').fetchone()[0]
            current=c.execute('SELECT status FROM applications WHERE job_id=?',(j['id'],)).fetchone()
            if not current or current['status'] not in ('Saved','Preparing','Ready for review','Approved for application') or not p['name'] or drafts>=5:continue
            # Only user-reviewed existing contacts, one draft per recipient per preparation.
            contacts=c.execute('SELECT * FROM contacts WHERE company=? COLLATE NOCASE AND optout=0 ORDER BY email',(j['company'],)).fetchall()
            for contact in contacts:
                email=contact['email']
                if email in used or c.execute("SELECT id FROM outreach WHERE email=? AND status NOT IN ('cancelled')",(email,)).fetchone():continue
                msg=w.make_draft(w.Draft(name=p['name'],company=j['company'],role=j['title'],contact=contact['name'],skills=j.get('matched',[])[:30],evidence=''))
                i=w.secrets.token_hex(12)
                c.execute("INSERT INTO outreach(id,email,job_id,subject,body,kind,status,created) VALUES(?,?,?,?,?,'introduction','draft',?)",(i,email,j['id'],msg['subject'],msg['body']+'\n\nIf you prefer no follow-up, please let me know.',w.now()))
                used.add(email);drafts+=1;break
        w.audit(c,'agent.review_prepared',f'{saved} saved; {drafts} drafts; no sending or submission')
    return {'saved':saved,'drafts':drafts,'sent':0,'submitted':0}

@w.app.post('/api/workspace/prepare-review')
def prepare_endpoint():return prepare_review()

def classify_reply(text):
    # Non-authoritative cues. Never infer an actual offer or rejection automatically.
    rules=[
        ('Possible rejection',r'\b(?:not moving forward|not selected|unfortunately|other candidates|unable to proceed)\b'),
        ('Possible interview request',r'\b(?:interview|schedule a call|availability|time slots)\b'),
        ('Possible information request',r'\b(?:send your|please share|provide your|could you confirm|salary expectations)\b'),
        ('Possible acknowledgment',r'\b(?:received your|thank you for applying|under review)\b')]
    labels=[label for label,pattern in rules if re.search(pattern,text,re.I)]
    return {'labels':labels or ['Needs manual review'],'note':'Heuristic signals only. Read original email; no status change or reply is sent.'}

@w.app.get('/api/workspace/reply-analysis')
def analyze_reply(outreach_id:str):
    message=preview(outreach_id)
    return {**classify_reply(str(message.get('subject',''))+' '+str(message.get('snippet',''))),'snippet':message.get('snippet','')}

@w.app.post('/api/workspace/google/restore')
def restore_google(a:w.Approval):
    if not a.confirm:w.fail(422,'Explicit approval required')
    cid,secret=w.config()
    with w.GOOGLE_LOCK:
        try:saved=vault.load_token(w.db_path())
        except Exception:w.fail(409,'Secure credential storage unavailable')
        if not saved or saved.get('client_id')!=cid:w.fail(409,'No remembered connection for this OAuth client; reconnect')
        with w.db() as c:expected=w.setting(c,'mailbox','')
        if not expected or expected!=saved.get('account'):w.fail(409,'Remembered mailbox does not match workspace')
        try:
            response=requests.post('https://oauth2.googleapis.com/token',data={'client_id':cid,'client_secret':secret,'refresh_token':saved['refresh_token'],'grant_type':'refresh_token'},timeout=15);response.raise_for_status();token=response.json()
            if token.get('scope') and not set(w.SCOPES).issubset(set(token['scope'].split())):raise ValueError('Missing scopes')
            identity=requests.get(w.GMAIL+'/profile',headers={'Authorization':'Bearer '+token['access_token']},timeout=15);identity.raise_for_status()
            if identity.json()['emailAddress'].casefold()!=expected:raise ValueError('Mailbox mismatch')
        except Exception:w.fail(409,'Remembered connection expired or invalid. Connect Google again.')
        w.TOKEN.clear();w.TOKEN.update(token,refresh_token=token.get('refresh_token') or saved['refresh_token'],account=expected,expires_at=time.time()+int(token.get('expires_in',3600)))
        if token.get('refresh_token'):
            try:vault.store_token(w.db_path(),cid,expected,token['refresh_token'])
            except Exception:pass
        with w.db() as c:w.audit(c,'google.restored','Verified remembered mailbox')
        return {'ok':True}

@w.app.post('/api/workspace/google/forget')
def forget_google(a:w.Approval):
    if not a.confirm:w.fail(422,'Explicit approval required')
    try:vault.forget_token(w.db_path())
    except Exception:w.fail(409,'Could not remove secure saved connection; check the configured credential vault')
    return {'ok':True}

def check_application_replies():
    """Inspect only original email application threads, without sending."""
    from urllib.parse import quote
    from email.utils import parseaddr
    from datetime import datetime,timezone
    with w.db() as c:
        rows=[dict(r) for r in c.execute("SELECT * FROM email_applications WHERE status='sent' AND provider_id IS NOT NULL ORDER BY created DESC LIMIT 50")]
    count=0;errors=0
    for row in rows:
        try:
            sent=w.google('GET',w.GMAIL+'/messages/'+quote(row['provider_id'],safe=''),params={'format':'metadata'})
            thread=sent.get('threadId')
            if not thread:raise ValueError('No thread')
            result=w.google('GET',w.GMAIL+'/threads/'+quote(thread,safe=''),params={'format':'metadata','metadataHeaders':['From','Subject']})
        except Exception:errors+=1;continue
        for msg in result.get('messages',[]):
            if msg.get('id')==row['provider_id'] or 'SENT' in msg.get('labelIds',[]):continue
            headers={h['name'].lower():h['value'] for h in msg.get('payload',{}).get('headers',[])}
            if parseaddr(headers.get('from',''))[1].casefold()!=row['recipient'].casefold():continue
            try:received=datetime.fromtimestamp(int(msg['internalDate'])/1000,timezone.utc)
            except (KeyError,ValueError,TypeError,OverflowError):continue
            if received<=datetime.fromisoformat(row['created']):continue
            with w.db() as c:
                if not c.execute("UPDATE email_applications SET status='replied' WHERE job_id=? AND status='sent'",(row['job_id'],)).rowcount:break
                c.execute("UPDATE applications SET status='Recruiter replied',updated=? WHERE job_id=? AND status='Applied'",(w.now(),row['job_id']))
                w.audit(c,'application.email.reply',row['job_id']+' — incoming message detected; read original in Gmail')
                count+=1
            break
    return {'replies':count,'errors':errors}
