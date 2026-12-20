"""Evidence-only resume tailoring and explainable review decisions."""
from pathlib import Path
from fastapi import File,Form,UploadFile
import workspace as w
from app import parse_resume,skills_in
from advanced import job_record

@w.app.post('/api/workspace/resume-evidence')
async def resume_evidence(job_id:str=Form(...),resume:UploadFile=File(...)):
    job,profile=job_record(job_id)
    ext=Path(resume.filename or '').suffix.lower()
    if ext not in ('.pdf','.docx','.txt'):w.fail(422,'PDF, DOCX or TXT required')
    data=await resume.read(5*1024*1024+1)
    if not data or len(data)>5*1024*1024:w.fail(422,'Resume exceeds size limit or is empty')
    try:text=parse_resume(data,ext)
    except Exception:w.fail(422,'Could not extract resume text')
    if not text.strip():w.fail(422,'Resume contains no extractable text')
    lines=[s.strip() for s in text.splitlines() if s.strip()][:3000]
    required=skills_in(job.get('description','')+' '+job.get('title',''))
    evidence=[]
    for skill in required:
        matches=[line[:500] for line in lines if skill.casefold() in {s.casefold() for s in skills_in(line)}][:3]
        if matches:evidence.append({'skill':skill,'quotes':matches})
    missing=[s for s in required if s not in {e['skill'] for e in evidence}]
    return {'title':job['title'],'company':job['company'],'evidence':evidence,'missing':missing,
        'coverage':round(100*len(evidence)/len(required)) if required else None,
        'note':'Keyword evidence from the supplied resume, not verified proficiency or employer ATS score. Reorder genuine evidence; never add skills you do not possess. Resume content is not persisted.'}

@w.app.get('/api/workspace/decision-brief')
def decision_brief():
    with w.db() as c:
        p=w.Profile.model_validate(w.setting(c,'profile',{}))
        ids=set(w.setting(c,'latest_job_ids',[]))
        applications={row['job_id']:row['status'] for row in c.execute('SELECT job_id,status FROM applications')}
        attempted={row['job_id'] for row in c.execute('SELECT job_id FROM email_applications')}
        jobs=[w.loads(row['data']) for row in c.execute('SELECT data FROM jobs')]
    result=[]
    for job in jobs:
        if job['id'] not in ids:continue
        score=job.get('score') or 0; reasons=[]; warnings=[]
        status=applications.get(job['id'])
        if score>=max(50,p.minimum_match):reasons.append('Matches configured score threshold')
        else:warnings.append('Low or unknown keyword match')
        grad=job.get('graduation_hint',{})
        if grad.get('status')=='review':warnings.append('Graduation cohort requires review')
        if job.get('experience_minimum') is None:warnings.append('Experience requirement unconfirmed')
        if not job.get('salary'):warnings.append('Compensation unconfirmed')
        if status and status not in ('Saved','Approved for application') or job['id'] in attempted:
            action='Track existing application'
        elif score<max(50,p.minimum_match) or grad.get('status')=='review':
            action='Review fit before shortlisting'
        else:action='Prepare application for review'
        result.append({'id':job['id'],'title':job['title'],'company':job['company'],'score':score,'action':action,'reasons':reasons,'warnings':warnings,'status':status})
    result.sort(key=lambda x:(x['action']!='Prepare application for review',-x['score'],x['id']))
    return {'items':result[:30],'note':'Explainable rule-based recommendations from last scan, not verified eligibility. No external actions.'}

@w.app.get('/api/workspace/outcome-metrics')
def outcome_metrics():
    with w.db() as c:
        status={r['status']:r['n'] for r in c.execute('SELECT status,COUNT(*) n FROM applications GROUP BY status')}
        sent=c.execute("SELECT COUNT(*) FROM email_applications WHERE status IN ('sent','replied') AND provider_id IS NOT NULL").fetchone()[0]
        replies=c.execute("SELECT COUNT(*) FROM email_applications WHERE status='replied' AND provider_id IS NOT NULL").fetchone()[0]
        outreach=c.execute("SELECT COUNT(*) FROM outreach WHERE status IN ('sent','replied') AND provider_id IS NOT NULL").fetchone()[0]
        outreach_replies=c.execute("SELECT COUNT(*) FROM outreach WHERE status='replied' AND provider_id IS NOT NULL").fetchone()[0]
        uncertain=c.execute("SELECT COUNT(*) FROM email_applications WHERE status IN ('sending','unknown')").fetchone()[0]
    def rate(n,d):return round(100*n/d,1) if d else None
    return {'application_status_counts':status,'email_applications':{'accepted_by_gmail':sent,'detected_replies':replies,'reply_rate':rate(replies,sent),'uncertain':uncertain},'outreach':{'accepted_by_gmail':outreach,'detected_replies':outreach_replies,'reply_rate':rate(outreach_replies,outreach)},'note':'Counts reflect this workspace only. Gmail acceptance is not employer acknowledgment; replies may be automated. Statuses are current recorded states, not cumulative conversion rates. No invented outcomes.'}
