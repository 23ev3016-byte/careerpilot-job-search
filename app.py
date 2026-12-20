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

ROOT = Path(__file__).resolve().parent
app = FastAPI(title='CareerPilot', version='0.1.0')
app.mount('/static', StaticFiles(directory=ROOT/'static'), name='static')
SKILLS = ['Python','Java','JavaScript','TypeScript','C++','C#','SQL','React','Next.js','Node.js','FastAPI','Flask','Django','AWS','Azure','GCP','Docker','Kubernetes','Linux','Git','Machine Learning','Deep Learning','NLP','TensorFlow','PyTorch','MATLAB','Simulink','Embedded Systems','PCB Design','Power Systems','Electrical Engineering','Excel','Power BI','Tableau','Data Analysis','Communication','Project Management','REST API','HTML','CSS','Go','Rust','FPGA','Verilog','VHDL','AutoCAD','PLC','SCADA','Computer Vision','PostgreSQL','MongoDB','Redis','Spark','Pandas','NumPy','Figma','Salesforce','SAP','Accounting','Financial Modeling','Digital Marketing']
class Plain(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]
    def handle_data(self,data): self.parts.append(data)
def clean(s):
    p=Plain(); p.feed(html.unescape(str(s or ''))); return ' '.join(p.parts).strip()
def skills_in(text):
    return [s for s in SKILLS if re.search(r'(?<![\w+])'+re.escape(s)+r'(?![\w+])',text,re.I)]
def parse_resume(data, ext):
    if ext=='.pdf':
        reader=PdfReader(io.BytesIO(data))
        if len(reader.pages)>40: raise ValueError('PDF exceeds 40 pages')
        return '\n'.join(p.extract_text() or '' for p in reader.pages)
    if ext=='.docx':
        d=Document(io.BytesIO(data)); return '\n'.join([p.text for p in d.paragraphs]+[c.text for t in d.tables for r in t.rows for c in r.cells])
    if ext=='.txt': return data.decode('utf-8')
    raise ValueError('Use PDF, DOCX or TXT')
class Search(BaseModel):
    boards:list[str]=Field(min_length=1,max_length=8)
    limit:int=Field(default=100,ge=1,le=8000)
    skills:list[str]=Field(default_factory=list,max_length=100)
    role:str=Field(default='',max_length=150)
    location:str=Field(default='',max_length=150)
class Draft(BaseModel):
    name:str=Field(min_length=1,max_length=120)
    company:str=Field(min_length=1,max_length=150)
    role:str=Field(min_length=1,max_length=200)
    contact:str=Field(default='Hiring Team',max_length=120)
    skills:list[str]=Field(default_factory=list,max_length=30)
    evidence:str=Field(default='',max_length=700)
    kind:str='introduction'

def safe_url(value):
    u=urlparse(str(value or '')); return str(value) if u.scheme=='https' and u.hostname and not u.username and not u.password else ''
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
            jobs.append(item)
    return jobs

def rank(job, skills, role, location):
    hay=job['title']+' '+job['description']; found=skills_in(hay); provided={s.casefold() for s in skills}
    matched=[s for s in found if s.casefold() in provided]; missing=[s for s in found if s.casefold() not in provided]
    if location and not any(x.strip().casefold() in job['location'].casefold() for x in location.split(',') if x.strip()): return None
    if role:
        terms=re.findall(r'[\w+#.]+',role.casefold()); role_score=sum(t in job['title'].casefold() for t in terms)/max(1,len(terms))
        if not role_score:return None
    else: role_score=0
    coverage=len(matched)/len(found) if found else None
    score=round(100*(0.7*(coverage or 0)+0.3*role_score)) if role else (round(100*coverage) if coverage is not None else None)
    return {**job,'score':score,'matched':matched,'missing':missing,'required_skill_mentions':found}

@app.get('/')
def home():return FileResponse(ROOT/'static'/'index.html')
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
    errors=[]; all_jobs={}; seen=set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures={pool.submit(fetch_board,b):b for b in dict.fromkeys(q.boards)}
        for f in concurrent.futures.as_completed(futures):
            try:
                for j in f.result(): all_jobs[j['id']]=j
            except Exception as e: errors.append({'board':futures[f],'error':str(e)[:180]})
    ranked=[]
    for j in all_jobs.values():
        item=rank(j,q.skills,q.role,q.location)
        if item and item['url'] not in seen:
            ranked.append(item); seen.add(item['url'])
    ranked.sort(key=lambda j:(j['score'] if j['score'] is not None else -1),reverse=True)
    return {'jobs':ranked[:q.limit],'total_matches':len(ranked),'fetched':len(all_jobs),'errors':errors,'checked_at':datetime.now(timezone.utc).isoformat()}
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
