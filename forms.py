"""Application preparation using public, read-only employer form metadata."""
import re
from urllib.parse import quote
import requests
from pydantic import BaseModel,Field
import tenancy
import workspace as w
from advanced import job_record,fresh_job,candidates
from fastapi import HTTPException
from concurrent.futures import ThreadPoolExecutor

def questions_from(data):
    out=[]
    # Do not collect demographic, compliance, or consent responses.
    for q in data.get('questions',[])[:150]:
        if not isinstance(q,dict):continue
        label=str(q.get('label',''))[:300]
        fields=[]
        for field in q.get('fields',[])[:20]:
            if not isinstance(field,dict):continue
            fields.append({'type':str(field.get('type','unknown'))[:50]})
        out.append({'label':label,'required':q.get('required') is True,'fields':fields})
    return out

@w.app.get('/api/workspace/form-checklist')
def checklist(job_id:str):
    saved,p=job_record(job_id)
    if saved.get('source')=='google':
        return {'job_id':job_id,'title':saved['title'],'url':w.safe_url(saved.get('url')),'questions':[],'mode':'listing handoff','note':'Found through Google Jobs. Confirm on the listing page that it is open and genuine before entering personal details.'}
    if saved.get('source')!='greenhouse':
        fresh,_=fresh_job(job_id)
        return {'job_id':job_id,'title':fresh['title'],'url':fresh['url'],'questions':[],'mode':'official form handoff','note':'Public form metadata unavailable for this provider. Review the official form manually.'}
    provider,slug,sep_id=job_id.split(':',2)
    if provider!='greenhouse' or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,79}',slug) or not re.fullmatch(r'\d{1,20}',sep_id) or slug!=saved['company']:w.fail(422,'Invalid Greenhouse job identifier')
    try:
        response=requests.get('https://boards-api.greenhouse.io/v1/boards/'+slug+'/jobs/'+sep_id,params={'questions':'true'},timeout=(4,12),allow_redirects=False)
        if response.status_code==404:w.fail(409,'Job no longer available through its public board')
        response.raise_for_status()
        if response.status_code!=200:raise ValueError('Unexpected response')
        data=response.json()
        if str(data.get('id'))!=sep_id:raise ValueError('Unexpected job ID')
        url=w.safe_url(data.get('absolute_url'))
        if not url:raise ValueError('Invalid listing URL')
    except (requests.RequestException,ValueError,TypeError):w.fail(502,'Could not retrieve public form metadata; verify the official listing')
    return {'job_id':job_id,'title':str(data.get('title',saved['title'])),'url':url,'questions':questions_from(data),'mode':'read-only Greenhouse form checklist','note':'Required fields are employer-provided hints. Review the live form for additional questions, consent and eligibility. Nothing has been submitted.'}

class Answers(BaseModel):
    job_id:str
    answers:dict[str,str]=Field(default_factory=dict,max_length=30)

@w.app.post('/api/workspace/form-preparation')
def preparation(x:Answers):
    j,p=job_record(x.job_id)
    warnings=w.fit_warnings(j,p)
    allowed={'full_name','email','phone','portfolio','availability','experience','education','cover_note'}
    if set(x.answers)-allowed or any(len(v)>2000 for v in x.answers.values()):w.fail(422,'Unsupported or oversized answer')
    # Values are intentionally transient, not stored in the database or sent.
    values={k:v.strip() for k,v in x.answers.items() if v.strip()}
    if p.get('name') and not values.get('full_name'):values['full_name']=p['name']
    return {'title':j['title'],'company':j['company'],'answers':values,'fit_warnings':warnings,'note':'Candidate-supplied text only; review before copying. No external submission or persistent answer storage.'}


# Reusable, explicitly confirmed non-sensitive career facts only. Do not persist
# eligibility attestations, salary, contact details, consent or job-specific answers.
MEMORY_FIELDS={'availability','experience','education','portfolio'}
MEMORY_ID='screening-answers'

class AnswerMemory(BaseModel):
    answers:dict[str,str]=Field(default_factory=dict,max_length=4)
    days:int=30
    confirm:bool=False

@w.app.get('/api/workspace/answer-memory')
def answer_memory():
    from library_store import purge,cipher
    with w.db() as c:
        purge(c)
        row=c.execute("SELECT payload,expires FROM private_library WHERE id=? AND kind='answers'",(MEMORY_ID,)).fetchone()
    if not row:return {'answers':{},'expires':None}
    crypt=cipher()
    try:payload=w.loads(crypt.decrypt(row['payload']))
    except Exception:w.fail(409,'Saved answers cannot be decrypted; delete them or restore the correct key')
    return {'answers':payload['answers'],'expires':row['expires']}

@w.app.put('/api/workspace/answer-memory')
def save_answer_memory(x:AnswerMemory):
    from library_store import purge,cipher,RETENTION,MAX_RECORDS
    from datetime import datetime,timedelta,timezone
    if not x.confirm or x.days not in RETENTION:w.fail(422,'Explicit consent and valid retention required')
    if set(x.answers)-MEMORY_FIELDS or any(len(v)>500 for v in x.answers.values()):
        w.fail(422,'Only supported reusable career facts up to 500 characters may be saved')
    answers={k:v.strip() for k,v in x.answers.items() if v.strip()}
    if not answers:w.fail(422,'Enter at least one reusable career fact')
    if 'portfolio' in answers and not w.safe_url(answers['portfolio']):w.fail(422,'Use a valid HTTPS portfolio link')
    encrypted=cipher().encrypt(w.dumps({'label':'Reusable application facts','answers':answers}).encode())
    stamp=datetime.now(timezone.utc)
    expires=(stamp+timedelta(days=x.days)).isoformat()
    with w.LOCK,w.db() as c:
        purge(c)
        exists=c.execute('SELECT 1 FROM private_library WHERE id=?',(MEMORY_ID,)).fetchone()
        if not exists and c.execute('SELECT COUNT(*) FROM private_library').fetchone()[0]>=MAX_RECORDS:w.fail(409,'Private library full; delete an existing item')
        c.execute("INSERT INTO private_library(id,kind,created,expires,payload) VALUES(?,'answers',?,?,?) ON CONFLICT(id) DO UPDATE SET created=excluded.created,expires=excluded.expires,payload=excluded.payload",(MEMORY_ID,stamp.isoformat(),expires,encrypted))
        w.audit(c,'answers.saved','Reusable career facts only')
    return {'expires':expires,'fields':sorted(answers)}

@w.app.delete('/api/workspace/answer-memory')
def delete_answer_memory():
    with w.LOCK,w.db() as c:
        c.execute("DELETE FROM private_library WHERE id=? AND kind='answers'",(MEMORY_ID,))
        w.audit(c,'answers.deleted','Reusable career facts')
    return {'ok':True}

def check_route(job):
    result={'job_id':job['id'],'title':job['title'],'company':job['company'],'route':'unverified','url':None,'email_options':[]}
    if job.get('source')=='google':
        return {**result,'route':'open the listing','url':w.safe_url(job.get('url')) or None,'note':'Found through Google Jobs, so it cannot be rechecked automatically. Confirm that it is open and genuine. No application submitted.'}
    try:
        fresh,p=fresh_job(job['id'])
        warnings=w.fit_warnings({**job,**fresh},p)
        if warnings:return {**result,'route':'fit review required','note':'; '.join(warnings)+'. No application submitted.'}
        url=w.safe_url(fresh.get('url'))
        if not url:return {**result,'note':'Official link unavailable; review manually.'}
        options=candidates(fresh.get('description',''))
        return {**result,'url':url,'route':'email instruction found' if options else 'official web form','email_options':options,'note':'Review current employer instructions and eligibility. No application submitted.'}
    except HTTPException as exc:
        return {**result,'note':'Current listing not returned by its public board.' if exc.status_code==409 else 'Could not revalidate the listing; retry manually.'}
    except Exception:
        return {**result,'note':'Could not revalidate the listing; retry manually.'}

@w.app.get('/api/workspace/application-readiness')
def readiness():
    """Read-only check of up to eight saved or approved, unattempted applications."""
    with w.db() as c:
        rows=c.execute("""SELECT j.data FROM jobs j JOIN applications a ON a.job_id=j.id
            LEFT JOIN email_applications e ON e.job_id=j.id
            WHERE a.status IN ('Saved','Preparing','Ready for review','Approved for application') AND e.job_id IS NULL
            ORDER BY a.updated DESC LIMIT 8""").fetchall()
        jobs=[w.loads(row['data']) for row in rows]
    if not jobs:return {'items':[],'submitted':0,'note':'No unattempted saved applications to check.'}
    with ThreadPoolExecutor(max_workers=3) as pool:
        items=list(pool.map(tenancy.bound(check_route),jobs))
    return {'items':items,'submitted':0,'note':'Checks up to eight recent saved applications; employer screening and actual submission remain unverified.'}

class DismissMismatch(BaseModel):
    job_ids:list[str]=Field(default_factory=list,max_length=30)
    confirm:bool=False

def pending_mismatches(c):
    p=w.setting(c,'profile',w.Profile().model_dump())
    rows=c.execute("""SELECT j.data FROM jobs j JOIN applications a ON a.job_id=j.id
        LEFT JOIN email_applications e ON e.job_id=j.id
        WHERE a.status IN ('Saved','Preparing','Ready for review','Approved for application') AND e.job_id IS NULL AND a.receipt=''
        ORDER BY a.updated DESC""").fetchall()
    items=[]
    for row in rows:
        job=w.loads(row['data'])
        warnings=w.fit_warnings(job,p)
        if warnings:items.append({'job_id':job['id'],'title':job['title'],'company':job['company'],'warnings':warnings})
        if len(items)>=30:break
    return items

@w.app.get('/api/workspace/queue-fit-review')
def queue_fit_review():
    with w.db() as c:items=pending_mismatches(c)
    return {'items':items,'note':'Current preference conflicts in unsubmitted saved jobs only. No records have been changed.'}

@w.app.post('/api/workspace/dismiss-mismatches')
def dismiss_mismatches(x:DismissMismatch):
    if not x.confirm or not x.job_ids:w.fail(422,'Review selected jobs and explicitly confirm')
    with w.LOCK,w.db() as c:
        current={item['job_id'] for item in pending_mismatches(c)}
        requested=set(x.job_ids)
        if not requested<=current:w.fail(409,'Queue or preferences changed; review the current list again')
        for job_id in sorted(requested):
            c.execute("UPDATE applications SET status='Not a fit',updated=? WHERE job_id=? AND status IN ('Saved','Preparing','Ready for review','Approved for application') AND receipt=''",(w.now(),job_id))
            w.audit(c,'application.fit.dismissed',job_id)
        # Cancel only unsent introduction drafts for these dismissed jobs.
        for job_id in sorted(requested):
            c.execute("UPDATE outreach SET status='cancelled' WHERE job_id=? AND status='draft' AND kind='introduction'",(job_id,))
        return {'dismissed':len(requested),'submitted':0,'note':'Unsubmitted mismatches marked Not a fit; history retained. No external action.'}
