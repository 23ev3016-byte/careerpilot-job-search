"""Evidence-grounded interview preparation and personal action queue."""
from datetime import datetime,timezone,timedelta
import workspace as w
from advanced import job_record
from skills import canonical
from pydantic import BaseModel,Field

class InterviewPrep(BaseModel):
    job_id:str

@w.app.post('/api/workspace/interview-prep')
def prepare(x:InterviewPrep):
    j,p=job_record(x.job_id)
    profile_skills={canonical(s) for s in p.get('skills',[])}
    matched=[s for s in j.get('matched',[]) if s.casefold() in profile_skills][:8]
    missing=j.get('missing',[])[:5]
    questions=[
        {'question':'Tell me about yourself and why this role interests you.','guidance':'Use your actual education, relevant skills and one genuine project; explain why '+j['title']+' at '+j['company']+' fits your goals.'},
        {'question':'Describe a difficult problem you solved.','guidance':'Use STAR: situation, task, action, result. State your personal contribution and verified outcome; do not invent metrics.'},
        {'question':'How would you approach an unfamiliar task?','guidance':'Clarify requirements, propose a small test, validate the result, and communicate uncertainty.'}]
    for skill in matched:
        questions.append({'question':'Explain a project or task where you used '+skill+'.','guidance':'Describe the actual implementation, alternatives, debugging, testing and what you learned. If you only studied it, say so.'})
    for skill in missing:
        questions.append({'question':'What is your current understanding of '+skill+'?','guidance':'Review the fundamentals and a small exercise; honestly distinguish study from professional experience.'})
    return {'title':j['title'],'company':j['company'],'questions':questions,'matched_skills':matched,'study_topics':missing,
        'evidence':p.get('evidence',''),'schedule':['20 min: review employer listing and role','40 min: revise relevant skills and practice one exercise','30 min: rehearse two truthful STAR examples','15 min: prepare questions for interviewer and check logistics'],
        'note':'Practice suggestions based on the stored listing and candidate profile, not actual employer interview questions or an assessment of eligibility.'}

@w.app.get('/api/workspace/action-center')
def action_center():
    with w.db() as c:
        scan=w.setting(c,'scan',{})
        profile=w.setting(c,'profile',{})
        statuses={row['status']:row['n'] for row in c.execute('SELECT status,COUNT(*) n FROM applications GROUP BY status')}
        drafts=c.execute("SELECT COUNT(*) FROM outreach WHERE status='draft'").fetchone()[0]
        uncertain=c.execute("SELECT COUNT(*) FROM outreach WHERE status IN ('unknown','sending')").fetchone()[0]+c.execute("SELECT COUNT(*) FROM email_applications WHERE status IN ('unknown','sending')").fetchone()[0]
        upcoming=0
        for row in c.execute("SELECT start FROM interviews WHERE status='created'"):
            try:
                when=datetime.fromisoformat(row['start'])
                if when.tzinfo is not None and datetime.now(timezone.utc)<=when<=datetime.now(timezone.utc)+timedelta(days=7):upcoming+=1
            except (ValueError,TypeError):continue
        items=[]
        if not profile.get('boards'):items.append({'tab':'profile','label':'Configure company boards','count':None})
        elif not scan.get('at'):items.append({'tab':'discover','label':'Run the first scan','count':None})
        elif scan.get('status')=='failed':items.append({'tab':'discover','label':'No job board responded; check scan errors and retry','count':None})
        elif not w.review_scan_ready(c):items.append({'tab':'discover','label':'Scan interrupted or in progress; complete a fresh scan before preparing a queue','count':None})
        elif scan.get('status')=='partial':items.append({'tab':'discover','label':'Some job boards failed; review scan report','count':None})
        if uncertain:items.append({'tab':'outreach','label':'Review uncertain delivery attempts in Gmail before retrying','count':uncertain})
        if drafts:items.append({'tab':'outreach','label':'Review prepared email drafts','count':drafts})
        pending=sum(statuses.get(k,0) for k in ('Saved','Preparing','Ready for review','Approved for application'))
        if pending:items.append({'tab':'applications','label':'Review saved applications','count':pending})
        if statuses.get('Recruiter replied',0):items.append({'tab':'applications','label':'Review recruiter replies','count':statuses['Recruiter replied']})
        if upcoming:items.append({'tab':'interviews','label':'Prepare for interviews in the next seven days','count':upcoming})
        if not w.TOKEN.get('access_token'):items.append({'tab':'outreach','label':'Connect or restore Google (optional)','count':None})
        return {'items':items,'last_scan':scan.get('at'),'scheduled':bool(profile.get('scheduled')),'auto_prepare':bool(profile.get('auto_prepare')),'note':'Review queue only. No external action has been taken.'}


@w.app.get('/api/workspace/progress')
def progress():
    """Rolling local activity. Never infer a submission from a status alone."""
    end=datetime.now(timezone.utc)
    periods={}
    with w.db() as c:
        for days in (1,7):
            window=((end-timedelta(days=days)).isoformat(),end.isoformat())
            def count(sql):
                return c.execute(sql,window).fetchone()[0]
            periods[str(days)]={
                'scan_reports':count("SELECT count(*) FROM audit WHERE action='jobs.scan' AND at BETWEEN ? AND ?"),
                'applications_touched':count("SELECT count(*) FROM applications WHERE updated BETWEEN ? AND ?"),
                'applied_with_receipt':count("""SELECT count(DISTINCT t.job_id) FROM transitions t
                    JOIN applications a USING(job_id) WHERE t.stage='Applied' AND a.receipt<>''
                    AND t.at BETWEEN ? AND ?"""),
                'interview_stage':count("SELECT count(DISTINCT job_id) FROM transitions WHERE stage='Interview' AND at BETWEEN ? AND ?"),
                'offer_stage':count("SELECT count(DISTINCT job_id) FROM transitions WHERE stage='Offer' AND at BETWEEN ? AND ?"),
                'outreach_drafts_created':count("SELECT count(*) FROM outreach WHERE created BETWEEN ? AND ?"),
            }
    return {'as_of':end.isoformat(),'periods':periods}
