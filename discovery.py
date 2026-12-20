"""Public ATS seed directory and review-only workflow."""
import re
from pydantic import BaseModel,Field
from workspace import app,db,setting,loads,audit,now
from advanced import fresh_job
GH="""enterpret cloudsek cloudflare superapp stripe databricks figma notion discord reddit airbnb lyft doordash roblox dropbox coinbase robinhood plaid affirm brex ramp rippling deel gusto checkr asana duolingo coursera udemy datadog mongodb elastic grafanalabs hashicorp confluent snowflake cockroachlabs timescale redis postman browserstack chargebee freshworks clevertap moengage tekion highspot thoughtspot rubrik cohesity nutanix zscaler crowdstrike sentinelone wiz snyk tenable rapid7 veeam purestorage scaleai anthropic openai huggingface waymo aurora anduril spacex rocketlab planet jobyaviation lucidmotors rivian ford ambarella groq cerebras tenstorrent dmatrix etas siemensenergy formenergy aurorasolar stem energyvault firstsolar enphase""".split()
LEVER="""merklescience fampay aeva brillio-2 palantir spotify netflix canva shopify wealthsimple uphold chainalysis polygonlabs matterport o9solutions vanta zapier loom sourcegraph retool mixpanel amplitude labelbox shieldai figureai appliedintuition chargepoint evgo volta zoox jobyaviation veeva hightouch""".split()
@app.get('/api/workspace/expanded-boards')
def expanded_boards():
    rows=[]
    for provider,slugs in [('greenhouse',GH),('lever',LEVER)]:
        for slug in dict.fromkeys(slugs):
            url=('https://job-boards.greenhouse.io/' if provider=='greenhouse' else 'https://jobs.lever.co/')+slug
            rows.append({'board':provider+':'+slug,'source':url,'status':'unverified seed; scan to validate'})
    return rows[:120]
def graduation_hint(description,year):
    found=[]
    for m in re.finditer(r'\b(?:graduating\s+in|graduation\s+year\s*[:\-]?|class\s+of|batch\s+of|graduates\s+of)\s*(20\d{2})(?:\s*(?:or|and|/|–|-)\s*(20\d{2}))?',description,re.I):
        found.extend(int(x) for x in m.groups() if x)
    years=sorted(set(found))
    return {'years':years,'status':'review' if years and year is not None and year not in years else 'mentioned' if years else 'unknown'}
class Queue(BaseModel):
    threshold:int=Field(default=50,ge=1,le=95)
    limit:int=Field(default=10,ge=1,le=30)
@app.post('/api/workspace/shortlist')
def shortlist(x:Queue):
    with db() as c:
        ids=set(setting(c,'latest_job_ids',[]))
        items=[loads(r['data']) for r in c.execute('SELECT data FROM jobs') if loads(r['data'])['id'] in ids]
        items=[j for j in items if j.get('score') is not None and j['score']>=x.threshold]
        items.sort(key=lambda j:(-j['score'],j['id']))
        added=[]
        for j in items:
            if len(added)>=x.limit:break
            if c.execute("INSERT OR IGNORE INTO applications(job_id,status,receipt,updated) VALUES(?,'Saved','',?)",(j['id'],now())).rowcount:added.append(j['id'])
        audit(c,'shortlist.prepared',str(len(added))+' jobs saved for review; no submission')
    return {'added':len(added),'job_ids':added,'submitted':0}
@app.get('/api/workspace/hiring-contacts')
def hiring_contacts(job_id:str):
    j,_=fresh_job(job_id)
    text=j.get('description','')
    found={}
    for m in re.finditer(r'\b(?:careers|jobs|recruitment|recruiting|talentacquisition|talent-acquisition|hiring|hr)(?:[._-][a-z0-9]+)?@[a-z0-9.-]+\.[a-z]{2,24}\b',text,re.I):
        before=text[max(0,m.start()-140):m.start()]
        evidence=text[max(0,m.start()-120):min(len(text),m.end()+90)].strip()
        if re.search(r'\b(?:do not|don.t|never|no unsolicited|not accept)\b',before,re.I):continue
        if not re.search(r'\b(?:recruit(?:ment|ing|er)?|hiring|career|application|job|resume|cv|talent)\b',before,re.I):continue
        if re.search(r'\b(?:privacy|accommodation|accessibility|disability|fraud|security|support)\b',evidence,re.I):continue
        email=m.group(0).casefold()
        found[email]={'email':email,'company':j['company'],'source':j['url'],'evidence':evidence}
    return {'contacts':list(found.values()),'note':'Review employer instructions and source before saving. No contact is inferred or emailed automatically.'}
