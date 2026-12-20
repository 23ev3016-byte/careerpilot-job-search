"""Application preparation using public, read-only employer form metadata."""
import re
from urllib.parse import quote
import requests
from pydantic import BaseModel,Field
import workspace as w
from advanced import job_record,fresh_job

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
    allowed={'full_name','email','phone','portfolio','availability','experience','education','cover_note'}
    if set(x.answers)-allowed or any(len(v)>2000 for v in x.answers.values()):w.fail(422,'Unsupported or oversized answer')
    # Values are intentionally transient, not stored in the database or sent.
    values={k:v.strip() for k,v in x.answers.items() if v.strip()}
    if p.get('name') and not values.get('full_name'):values['full_name']=p['name']
    return {'title':j['title'],'company':j['company'],'answers':values,'note':'Candidate-supplied text only; review before copying. No external submission or persistent answer storage.'}
