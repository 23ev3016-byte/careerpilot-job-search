"""Opt-in, local encrypted retention. No original resume binaries or interview answers."""
import json, os, re, secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from fastapi import File, Form, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
import tenancy
import resume_draft
import workspace as w
from app import parse_resume

MAX_RECORDS=40
RETENTION=(7,30,90)

def cipher():
    try:
        from cryptography.fernet import Fernet
        key=tenancy.tenant_key('library') or Path(os.environ['CAREERPILOT_LIBRARY_KEY_FILE']).read_bytes().strip()
        return Fernet(key)
    except Exception:
        w.fail(503,'Encrypted library unavailable. Configure a private library key file and cryptography dependency.')

def purge(c):
    c.execute('DELETE FROM private_library WHERE expires<=?',(w.now(),))

def add_record(kind,payload,days,confirm):
    if not confirm or days not in RETENTION:w.fail(422,'Explicit storage consent and 7, 30 or 90 day retention required')
    encrypted=cipher().encrypt(json.dumps(payload,ensure_ascii=False).encode('utf-8'))
    now=datetime.now(timezone.utc)
    identifier=secrets.token_hex(16)
    with w.LOCK,w.db() as c:
        purge(c)
        if c.execute('SELECT COUNT(*) FROM private_library').fetchone()[0]>=MAX_RECORDS:w.fail(409,'Library full. Delete an existing item first.')
        c.execute('INSERT INTO private_library VALUES(?,?,?,?,?)',(identifier,kind,now.isoformat(),(now+timedelta(days=days)).isoformat(),encrypted))
        w.audit(c,'library.saved',kind)
    return {'id':identifier,'kind':kind,'expires':(now+timedelta(days=days)).isoformat()}

@w.app.get('/api/workspace/private-library')
def listing():
    with w.db() as c:
        purge(c)
        rows=c.execute("SELECT * FROM private_library WHERE kind IN ('resume','practice') ORDER BY created DESC").fetchall()
    try: crypt=cipher()
    except w.HTTPException:
        return {'available':False,'items':[{'id':r['id'],'kind':r['kind'],'created':r['created'],'expires':r['expires'],'locked':True} for r in rows],
                'note':'Key unavailable. Existing records can still be deleted.'}
    out=[]
    for r in rows:
        item={k:r[k] for k in ('id','kind','created','expires')}
        try:
            p=json.loads(crypt.decrypt(r['payload']))
            item['label']=p['label']
            if r['kind']=='practice':item['sections']=p['sections']
        except Exception:item['locked']=True
        out.append(item)
    return {'available':True,'items':out,'note':'Opt-in encrypted extracted text and structure-only practice records. Expired records are removed on access or maintenance. No interview answers stored.'}

@w.app.post('/api/workspace/private-library/resume')
async def save_resume(label:str=Form(...),days:int=Form(30),confirm:bool=Form(False),resume:UploadFile=File(...)):
    if not confirm or days not in RETENTION:w.fail(422,'Explicit storage consent and allowed retention required')
    cipher()
    label=label.strip()
    if not label or len(label)>100:w.fail(422,'Enter a version label up to 100 characters')
    ext=Path(resume.filename or '').suffix.lower()
    if ext not in ('.pdf','.docx','.txt'):w.fail(422,'PDF, DOCX or TXT required')
    data=await resume.read(5*1024*1024+1)
    if not data or len(data)>5*1024*1024:w.fail(422,'Invalid resume size')
    try:text=parse_resume(data,ext)
    except Exception:w.fail(422,'Could not extract resume text')
    if not text.strip() or len(text)>100000:w.fail(422,'Resume text is empty or exceeds retention limit')
    return add_record('resume',{'label':label,'text':text,'layout':resume_draft.build(data,ext,text)},days,confirm)

class PracticeRecord(BaseModel):
    label:str=Field(min_length=1,max_length=100)
    sections:list[bool]=Field(min_length=4,max_length=4)
    days:int=30
    confirm:bool=False

@w.app.post('/api/workspace/private-library/practice')
def save_practice(x:PracticeRecord):
    if not x.label.strip():w.fail(422,'Enter a practice label')
    return add_record('practice',{'label':x.label.strip(),'sections':x.sections},x.days,x.confirm)

def saved_resume(identifier):
    with w.db() as c:
        purge(c)
        row=c.execute("SELECT payload FROM private_library WHERE id=? AND kind='resume'",(identifier,)).fetchone()
    if not row:w.fail(404,'Resume version missing or expired')
    crypt=cipher()
    try:payload=json.loads(crypt.decrypt(row['payload']))
    except Exception:w.fail(409,'Cannot decrypt version with the configured key')
    return payload['text'],payload.get('layout')

@w.app.get('/api/workspace/private-library/{identifier}/download')
def download(identifier:str):
    return Response(content=saved_resume(identifier)[0],media_type='text/plain',headers={'Content-Disposition':'attachment; filename="careerpilot-resume-version.txt"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

@w.app.delete('/api/workspace/private-library/{identifier}')
def delete(identifier:str):
    with w.LOCK,w.db() as c:
        purge(c)
        result=c.execute('DELETE FROM private_library WHERE id=?',(identifier,))
        if not result.rowcount:w.fail(404,'Record not found')
        w.audit(c,'library.deleted','Private record')
    return {'ok':True}
