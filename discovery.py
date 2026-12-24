"""Public ATS seed directory and review-only workflow."""
import re
from pydantic import BaseModel,Field
from workspace import app,db,setting,loads,audit,now
from advanced import fresh_job
PUBLIC_PAGES={'greenhouse':'https://job-boards.greenhouse.io/','lever':'https://jobs.lever.co/','ashby':'https://jobs.ashbyhq.com/'}
GH="""enterpret cloudsek cloudflare superapp stripe databricks figma notion discord reddit airbnb lyft doordash roblox dropbox coinbase robinhood plaid affirm brex ramp rippling deel gusto checkr asana duolingo coursera udemy datadog mongodb elastic grafanalabs hashicorp confluent snowflake cockroachlabs timescale redis postman browserstack chargebee freshworks clevertap moengage tekion highspot thoughtspot rubrik cohesity nutanix zscaler crowdstrike sentinelone wiz snyk tenable rapid7 veeam purestorage scaleai anthropic openai huggingface waymo aurora anduril spacex rocketlab planet jobyaviation lucidmotors rivian ford ambarella groq cerebras tenstorrent dmatrix etas siemensenergy formenergy aurorasolar stem energyvault firstsolar enphase""".split()
LEVER="""merklescience fampay aeva brillio-2 palantir spotify netflix canva shopify wealthsimple uphold chainalysis polygonlabs matterport o9solutions vanta zapier loom sourcegraph retool mixpanel amplitude labelbox shieldai figureai appliedintuition chargepoint evgo volta zoox jobyaviation veeva hightouch""".split()
ASHBY="""linear ashby ramp notion perplexity cursor vercel replit elevenlabs mistral hedra mercor modal railway supabase""".split()
# Boards that listed at least five openings in India, or an early-career one, when checked on INDIA_CHECKED.
INDIA_CHECKED='2026-12-25'
INDIA={'greenhouse':"""cloudsek rubrik inmobi squarepointcapital enterpret sigmoid gleanwork towerresearchcapital okta mongodb zscaler purestorage databricks stripe coupang
anaplan payoneer highradius tide gitlab razorpaysoftwareprivatelimited hackerrank quince roblox truecaller fivetran netskope asteralabs imc
chargepoint glance sumologic graphcore logicmonitor twilio elastic gravitonresearchcapital zoominfo anthropic commvault groww turing ivalua worldquant
alphagrepsecurities datadog druva samsara coinbase singlestore tenstorrent yugabyte""",
 'lever':"""paytm brillio-2 zeta hevodata veeva safe fampay aeratechnology meesho mindtickle acceldata linkedin nium cred ion 100ms coupa aeva gushwork
merklescience""",
 'ashby':"""apollo sarvam sophos tekion lyzr bureau signoz airwallex ema openai snowflake clickhouse vultr elevenlabs harvey spotdraft anyscale atlan cerebras"""}
@app.get('/api/workspace/india-boards')
def india_boards():
    return [{'board':provider+':'+slug,'source':PUBLIC_PAGES[provider]+slug,'status':'had openings in India on '+INDIA_CHECKED} for provider,slugs in INDIA.items() for slug in slugs.split()]
@app.get('/api/workspace/ashby-boards')
def ashby_boards():
    return [{'board':'ashby:'+slug,'source':'https://jobs.ashbyhq.com/'+slug,'status':'unverified seed; scan to validate'} for slug in ASHBY]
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
        from workspace import latest_jobs,review_scan_ready,opportunity_order
        if not review_scan_ready(c):return {'added':0,'job_ids':[],'submitted':0,'note':'Rescan before shortlisting retained results.'}
        items=latest_jobs(c)
        from workspace import fit_warnings,Profile
        p=setting(c,'profile',Profile().model_dump())
        items=[j for j in items if j.get('score') is not None and j['score']>=x.threshold and not fit_warnings(j,p)]
        items.sort(key=opportunity_order)
        added=[]
        for j in items:
            if len(added)>=x.limit:break
            if c.execute("INSERT OR IGNORE INTO applications(job_id,status,receipt,updated) VALUES(?,'Saved','',?)",(j['id'],now())).rowcount:added.append(j['id'])
        audit(c,'shortlist.prepared',str(len(added))+' jobs saved for review; no submission')
    return {'added':len(added),'job_ids':added,'submitted':0}
def extract_hiring_contacts(j):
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
    return list(found.values())
@app.get('/api/workspace/hiring-contacts')
def hiring_contacts(job_id:str):
    j,_=fresh_job(job_id)
    return {'contacts':extract_hiring_contacts(j),'note':'Review employer instructions and source before saving. No contact is inferred or emailed automatically.'}

@app.get('/api/workspace/contact-suggestions')
def contact_suggestions():
    """Propose role-based contacts from current high-scoring listings; no sending."""
    with db() as c:
        ids=set(setting(c,'latest_job_ids',[]))
        jobs=[loads(r['data']) for r in c.execute('SELECT data FROM jobs') if loads(r['data'])['id'] in ids]
        known={r['email'].casefold() for r in c.execute('SELECT email FROM contacts')}
    jobs=[j for j in jobs if (j.get('score') or 0)>=50 and j.get('graduation_hint',{}).get('status')!='review']
    jobs.sort(key=lambda j:(-j['score'],j['id']))
    proposals=[]
    for j in jobs[:30]:
        for item in extract_hiring_contacts(j):
            if item['email'] in known:continue
            known.add(item['email'])
            proposals.append({**item,'job_id':j['id'],'title':j['title']})
            if len(proposals)>=20:break
        if len(proposals)>=20:break
    return {'contacts':proposals,'note':'Evidence from latest scan; revalidate specific listing before saving. No contact saved or message sent.'}

@app.get('/api/workspace/company-contact-research')
def company_contact_research():
    """Check public boards for explicit company-wide hiring contact invitations."""
    from app import fetch_board
    from workspace import fit_warnings,Profile
    from concurrent.futures import ThreadPoolExecutor
    with db() as c:
        p=setting(c,'profile',Profile().model_dump())
        ids=set(setting(c,'latest_job_ids',[]))
        jobs=[loads(row['data']) for row in c.execute('SELECT data FROM jobs')]
        known={row['email'].casefold() for row in c.execute('SELECT email FROM contacts')}
    boards={}
    for job in sorted(jobs,key=lambda x:-(x.get('score') or 0)):
        if job['id'] not in ids or (job.get('score') or 0)<50 or fit_warnings(job,p):continue
        key=job.get('source','')+':'+job.get('company','')
        if re.fullmatch(r'(greenhouse|lever|ashby):[a-z0-9][a-z0-9_-]{0,79}',key):boards.setdefault(key,job)
        if len(boards)>=6:break
    def research(board):
        provider,slug=board.split(':',1)
        public=PUBLIC_PAGES[provider]+slug
        info={'board':board,'company':slug,'url':public,'status':'checked','contacts':[]}
        try:
            for job in fetch_board(board):
                for item in extract_hiring_contacts(job):
                    # Other job's role-specific email instructions cannot authorize outreach to the target role.
                    if re.search(r'\b(?:general (?:hiring|recruitment|career|job|employment) (?:questions|inquiries|enquiries)|(?:questions|inquiries|enquiries) about (?:our )?(?:careers|recruitment|hiring)|(?:careers|recruitment|hiring) (?:questions|inquiries|enquiries))\b',item['evidence'],re.I):
                        info['contacts'].append({**item,'source_job_id':job['id'],'source_title':job['title']})
        except Exception:info['status']='unverified; public board did not respond'
        return info
    with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(research,boards))
    contacts=[]
    for result in results:
        for item in result.pop('contacts'):
            if item['email'] not in known and len(contacts)<20:
                known.add(item['email']);contacts.append(item)
    return {'companies':results,'contacts':contacts,'note':'Checks up to six companies from current strong matches. Only explicit general hiring contact invitations are proposed. Review the original source; no message sent. A company board may not publish an email.'}
