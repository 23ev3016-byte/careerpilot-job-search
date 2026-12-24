"""CareerPilot MVP — local, single-user career workspace."""
import re, io, html, concurrent.futures, hashlib
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
import requests
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pypdf import PdfReader
from docx import Document
from skills import SKILLS, skills_in, canonical, optional_skills

ROOT = Path(__file__).resolve().parent
app = FastAPI(title='CareerPilot', version='0.1.0')
app.mount('/static', StaticFiles(directory=ROOT/'static'), name='static')
class Plain(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]
    def handle_data(self,data): self.parts.append(data)
def clean(s):
    p=Plain(); p.feed(html.unescape(str(s or ''))); return ' '.join(p.parts).strip()
def parse_resume(data, ext):
    if ext=='.pdf':
        reader=PdfReader(io.BytesIO(data))
        if len(reader.pages)>40: raise ValueError('PDF exceeds 40 pages')
        return '\n'.join(p.extract_text() or '' for p in reader.pages)
    if ext=='.docx':
        from zipfile import ZipFile
        with ZipFile(io.BytesIO(data)) as archive:
            parts=archive.infolist()
            if len(parts)>1000 or sum(part.file_size for part in parts)>32*1024*1024:
                raise ValueError('Document exceeds expansion limit')
            if any(part.filename.lower().endswith('vbaproject.bin') for part in parts):
                raise ValueError('Macro documents are unsupported')
        d=Document(io.BytesIO(data)); return '\n'.join([p.text for p in d.paragraphs]+[c.text for t in d.tables for r in t.rows for c in r.cells])
    if ext=='.txt': return data.decode('utf-8')
    raise ValueError('Use PDF, DOCX or TXT')
class Search(BaseModel):
    boards:list[str]=Field(min_length=1,max_length=8)
    limit:int=Field(default=100,ge=1,le=8000)
    skills:list[str]=Field(default_factory=list,max_length=100)
    role:str=Field(default='',max_length=150)
    location:str=Field(default='',max_length=150)
    technical_only:bool=False
class Draft(BaseModel):
    name:str=Field(min_length=1,max_length=120)
    company:str=Field(min_length=1,max_length=150)
    role:str=Field(min_length=1,max_length=200)
    contact:str=Field(default='Hiring Team',max_length=120)
    skills:list[str]=Field(default_factory=list,max_length=30)
    evidence:str=Field(default='',max_length=700)
    kind:str='introduction'

def safe_url(value):
    if not isinstance(value,str) or re.search(r'[\s\x00-\x1f\\]',value):return ''
    try:
        u=urlparse(value)
        if u.scheme=='https' and u.hostname and u.username is None and u.port in (443,None):return value
    except ValueError:pass
    return ''
def fetch_board(board):
    provider, sep, slug=board.strip().lower().partition(':')
    if not sep or provider not in ('greenhouse','lever','ashby') or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,79}',slug):
        raise ValueError('Use greenhouse:company, lever:company or ashby:company')
    if provider=='greenhouse':url=f'https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true'
    elif provider=='lever':url=f'https://api.lever.co/v0/postings/{slug}?mode=json'
    else:url=f'https://api.ashbyhq.com/posting-api/job-board/{slug}'
    response=requests.get(url,timeout=(4,12),headers={'Accept':'application/json'},allow_redirects=False)
    response.raise_for_status()
    if response.status_code!=200: raise ValueError('Unexpected provider response')
    data=response.json(); rows=data.get('jobs',[]) if provider in ('greenhouse','ashby') and isinstance(data,dict) else data
    if not isinstance(rows,list): raise ValueError('Unexpected provider data')
    jobs=[]
    for row in rows[:1000]:
        if not isinstance(row,dict):continue
        if provider=='greenhouse':
            title=row.get('title',''); location=(row.get('location') or {}).get('name',''); desc=clean(row.get('content')); link=safe_url(row.get('absolute_url'))
        elif provider=='lever':
            title=row.get('text',''); location=(row.get('categories') or {}).get('location',''); desc=clean(row.get('descriptionPlain') or row.get('description'))+' '+clean(' '.join(str(x.get('content','')) for x in row.get('lists',[]))); link=safe_url(row.get('applyUrl') or row.get('hostedUrl'))
        else:
            if row.get('isListed') is not True:continue
            title=row.get('title','')
            location=' · '.join(dict.fromkeys([str(row.get('location') or '')]+[str(x.get('location') or '') for x in (row.get('secondaryLocations') or []) if isinstance(x,dict)])).strip(' ·')
            desc=str(row.get('descriptionPlain') or clean(row.get('descriptionHtml')))
            link=safe_url(row.get('applyUrl') or row.get('jobUrl'))
            if not link or urlparse(link).hostname!='jobs.ashbyhq.com':continue
        ident=row.get('id')
        if provider=='ashby' and link and ident is None:
            ident=hashlib.sha256(link.split('?')[0].encode()).hexdigest()[:32]
        if title and link and ident is not None:
            item=dict(id=f'{provider}:{slug}:{ident}',company=slug,title=title,location=location,description=desc[:16000],url=link,source=provider)
            if provider=='ashby':
                item.update(employment_type=row.get('employmentType'),published_at=row.get('publishedAt'))
            elif provider=='greenhouse':
                item['provider_updated_at']=row.get('updated_at')
            jobs.append(item)
    return jobs

# Title evidence, not guessed eligibility. Generic seniority words do not establish a role match.
GENERIC={'intern','internship','trainee','graduate','junior','associate','entry','level','fresher','freshers','interns','trainees','new','grad','role','position','jobs','job','and','or','the','of','for','a','an'}
TECHNICAL=r'\b(?:engineer(?:ing)?|developer|software|programmer|data scientist|data analyst|analytics engineer|machine learning|artificial intelligence|ai|ml|devops|sre|cloud|embedded|firmware|hardware|electrical|electronics|power systems?|renewable|robotics|automation|semiconductor|analog|digital design|vlsi|fpga|cybersecurity|security engineer|network engineer|technical support|qa|quality assurance|test engineer|research engineer|research scientist)\b'
NONTECH=r'\b(?:compliance|investigations?|aml|kyc|fraud|accounting|sales|marketing|recruit(?:er|ment|ing)|customer success|human resources|legal|finance|financial|business development|operations associate|customer support|risk analyst)\b'
FAMILIES={
 'software':r'\b(?:software|developer|programmer|full stack|frontend|front end|backend|back end|web development|swe)\b',
 'data':r'\b(?:data science|data scientist|data analytics|data analyst|data engineer|analytics engineer|business intelligence|bi analyst)\b',
 'ai':r'\b(?:machine learning|deep learning|artificial intelligence|ai|ml|nlp|computer vision|llm)\b',
 'electrical':r'\b(?:electrical|electronics|power systems?|power electronics|renewable energy|energy engineer|control systems?|instrumentation|electromechanical)\b',
 'embedded':r'\b(?:embedded|firmware|microcontroller|automotive electronics|ecu|robotics|iot|hardware)\b',
 'chip':r'\b(?:semiconductor|vlsi|asic|fpga|analog|mixed signal|digital design|rtl|silicon|ic design|characterization)\b',
 'cloud':r'\b(?:cloud|devops|sre|site reliability|platform engineer|infrastructure engineer|network engineer)\b',
 'security':r'\b(?:cybersecurity|cyber security|security (?:and automation )?engineer|security analyst|security research(?:er)?|security consultant|application security|information security)\b',
 'test':r'\b(?:qa|quality assurance|test engineer|validation engineer|verification engineer|characterization)\b',
}
# Internships are broad: a neighbouring technical field is shown, with a lower title score than the target itself.
EARLY=r'\b(?:intern|internship|trainee|apprentice|graduate|new grad|fresher)s?\b'
NEIGHBOURS={'software':{'data','ai','cloud','security','test'},'data':{'ai','software'},'ai':{'data','software'},
 'cloud':{'software','security'},'security':{'software','cloud'},'test':{'software'},
 'embedded':{'chip','electrical'},'chip':{'embedded','electrical'},'electrical':{'embedded','chip'}}
INDIAN_CITIES={'bangalore','bengaluru','mumbai','bombay','pune','hyderabad','chennai','delhi','new delhi','gurgaon','gurugram','noida','greater noida','lucknow','kolkata','ahmedabad','kochi','cochin','thiruvananthapuram','trivandrum','chandigarh','jaipur','indore','mysore','mysuru','navi mumbai'}
CITY_ALIASES=[{'bangalore','bengaluru'},{'bombay','mumbai'},{'gurgaon','gurugram'},{'mysore','mysuru'},{'kochi','cochin'},{'trivandrum','thiruvananthapuram'},{'delhi','new delhi'}]
# General graduate intakes often leave the field out of the title. They are shown for a manual check, not as a match.
PROGRAMME=r'\b(?:graduate (?:engineer(?:ing)?|technical|technology|software|it) (?:trainees?|apprentices?|program(?:me)?)|(?:off campus|campus) (?:drive|hiring|recruitment)|graduate trainees?)\b'
OTHER_FIELD=r'\b(?:mechanical|civil|chemical|cad|cae|production|manufacturing|mining|metallurg\w*|textile|automobile|marine|drawing|draughts\w*|maintenance|o&m|wind|solar|hr|mba)\b'
PROGRAMME_REASON='Graduate programme; the title does not name your target field'
def norm(value):return re.sub(r'\s+',' ',re.sub(r'[-_/]+',' ',str(value or '').casefold())).strip()
def words(value):return set(re.findall(r'[a-z0-9]+(?:[+#]+)?',norm(value)))
def phrase(value,text):return bool(re.search(r'(?<![a-z0-9])'+re.escape(value)+r'(?![a-z0-9])',text))
def title_fit(title,role='',technical_only=False):
    t=norm(title)
    matched={k for k,v in FAMILIES.items() if re.search(v,t)}
    technical=bool(re.search(TECHNICAL,t) or matched)
    if technical_only and re.search(r'\b(recruiter|business developer|sales representative|sales engineer|product manager|hardware store)\b',t):
        return False,0,'Primary role is recruiting, business, sales or product management'
    conflict=bool(re.search(NONTECH,t))
    # A clear engineering title can coexist with a business-domain modifier.
    strong=bool(re.search(r'\b(?:engineer(?:ing)?|developer|scientist|programmer|architect)\b',t))
    if technical_only and (not technical or (conflict and not strong)):
        return False,0,'Not a clearly technical title'
    if not role.strip():return True,0,'Technical title filter' if technical_only else 'No target title specified'
    targets=[norm(x) for x in re.split(r'[,;|]',role) if norm(x)]
    title_words=words(t)
    for target in targets:
        terms=words(target)-GENERIC
        families={k for k,v in FAMILIES.items() if re.search(v,target)}
        if families:
            if families=={'software'} and 'embedded' in matched and not re.search(r'\b(?:software|swe)\b',t):continue
            if families&matched:return True,1,'Target role family: '+', '.join(sorted(families&matched))
            continue
        if not terms:
            if technical_only and technical:return True,.5,'Broad early-career target; technical title'
            if words(target)&title_words:return True,.5,'Broad title match'
            continue
        if terms<=title_words or phrase(target,t):return True,1,'Target title terms matched'
        if terms=={'engineer'} and strong:return True,.8,'Engineering title'
    if re.search(EARLY,t) and not conflict:
        near={k for x in targets for f,v in FAMILIES.items() if re.search(v,x) for k in NEIGHBOURS[f]}&matched
        if near:return True,.5,'Internship or graduate role in a related field: '+', '.join(sorted(near))
    if re.search(PROGRAMME,t) and not matched and not conflict and not re.search(OTHER_FIELD,t):return True,.2,PROGRAMME_REASON
    return False,0,'Target role title/family not matched'
def location_fit(location,target):
    if not target.strip():return True
    text=norm(location)
    for option in [norm(s) for s in target.split(',') if s.strip()]:
        aliases=next((group for group in CITY_ALIASES if option in group),{option})
        if any(phrase(alias,text) for alias in aliases):return True
        if option=='india' and any(phrase(city,text) for city in INDIAN_CITIES):return True
    return False
def rank(job, skills, role, location,technical_only=False):
    hay=job['title']+' '+job['description']; found=skills_in(hay); provided={canonical(s) for s in skills}
    matched=[s for s in found if s.casefold() in provided]; missing=[s for s in found if s.casefold() not in provided]
    if not location_fit(job.get('location',''),location):return None
    ok,role_score,reason=title_fit(job['title'],role,technical_only)
    if not ok:return None
    coverage=len(matched)/len(found) if found else None
    score=round(100*(0.7*(coverage or 0)+0.3*role_score)) if role else (round(100*coverage) if coverage is not None else None)
    return {**job,'score':score,'matched':matched,'missing':missing,'required_skill_mentions':found,'optional_skills':optional_skills(job['title'],job['description']),'title_match_reason':reason}

@app.get('/')
def home():
    page='workspace.html' if getattr(app.state,'workspace_enabled',False) else 'index.html'
    return FileResponse(ROOT/'static'/page)
@app.get('/classic')
def classic():return FileResponse(ROOT/'static'/'index.html')
@app.get('/api/health')
def health():return {'status':'ok','version':'0.1.0'}
@app.post('/api/resume')
async def resume(file:UploadFile=File(...)):
    data=await file.read(5*1024*1024+1)
    if len(data)>5*1024*1024: raise HTTPException(413,'Maximum file size is 5 MB')
    try: text=parse_resume(data,Path(file.filename or '').suffix.lower())
    except Exception: raise HTTPException(422,'Could not read resume; use a valid PDF, DOCX or UTF-8 TXT file')
    if not text.strip(): raise HTTPException(422,'No text extracted; use a text-based resume (scanned PDF OCR not supported)')
    return {'skills':skills_in(text),'characters':len(text),'note':'Review detected skills before searching. Resume text is not persisted.'}
@app.post('/api/jobs')
def jobs(q:Search):
    from public_catalogue import fetch_public
    errors=[]; all_jobs={}; seen=set(); sources={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures={pool.submit(fetch_public,b,fetch_board):b for b in dict.fromkeys(q.boards)}
        for f in concurrent.futures.as_completed(futures):
            try:
                rows,info=f.result();sources[futures[f]]=info
                for j in rows: all_jobs[j['id']]={**j,'catalogue_source':info}
            except Exception as e: errors.append({'board':futures[f],'error':str(e)[:180]})
    ranked=[]
    for j in all_jobs.values():
        item=rank(j,q.skills,q.role,q.location,q.technical_only)
        if item and item['url'] not in seen:
            ranked.append(item); seen.add(item['url'])
    ranked.sort(key=lambda j:(j['score'] if j['score'] is not None else -1),reverse=True)
    return {'jobs':ranked[:q.limit],'total_matches':len(ranked),'fetched':len(all_jobs),'errors':errors,'sources':sources,'checked_at':datetime.now(timezone.utc).isoformat()}
@app.post('/api/draft')
def draft(d:Draft):
    if d.kind not in ('introduction','followup'): raise HTTPException(422,'Unknown draft type')
    relevant=', '.join(s.strip() for s in d.skills if s.strip())
    evidence=(' '+d.evidence.strip()) if d.evidence.strip() else ''
    if d.kind=='followup':
        subject=f'Following up — {d.role} at {d.company}'
        body=f'Hello {d.contact},\n\nI wanted to follow up on my earlier message regarding the {d.role} opportunity at {d.company}. I remain interested and would appreciate any update when convenient.\n\nThank you for your time.\n\nBest regards,\n{d.name}'
    else:
        subject=f'Interest in {d.role} — {d.name}'
        skill_sentence=f' My relevant skills include {relevant}.' if relevant else ''
        body=f'Hello {d.contact},\n\nI am interested in the {d.role} opportunity at {d.company}.{skill_sentence}{evidence}\n\nI would appreciate the chance to discuss whether my profile fits your team’s needs. I can share my resume or additional details if helpful.\n\nThank you for your time.\n\nBest regards,\n{d.name}'
    return {'subject':subject,'body':body,'sent':False}
