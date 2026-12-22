from fastapi.testclient import TestClient
import workspace as w

def test_application_page(tmp_path,monkeypatch):
    monkeypatch.setattr(w,'DB',tmp_path/'pages.sqlite3')
    with w.db() as c:
        for i in range(25):
            ident=f'job{i:02}'
            status='Saved' if i%2==0 else 'Preparing'
            job={'id':ident,'title':'Firmware Engineer','company':'Example','location':'Pune' if i%2 else 'Bengaluru'}
            c.execute('INSERT INTO jobs(id,data,seen) VALUES(?,?,?)',(ident,w.dumps(job),'2026-12-22'))
            c.execute('INSERT INTO applications(job_id,status,receipt,updated) VALUES(?,?,?,?)',(ident,status,'','2026-12-22'))
        c.execute('INSERT INTO planning VALUES(?,?,?)',('job00','example note','2026-12-30'))
    c=TestClient(w.app,headers={'X-CareerPilot':'local'})
    path='/api/workspace/application-page'
    a=c.get(path).json();b=c.get(path,params={'offset':12}).json();last=c.get(path,params={'offset':24}).json()
    assert a['total']==25 and len(a['items'])==12 and len(b['items'])==12 and len(last['items'])==1
    assert len({x['job_id'] for x in a['items']+b['items']+last['items']})==25
    assert a['items'][0]['notes']=='example note' and a['items'][0]['history'][0]['stage']=='Saved'
    assert a['items'][0]['job']['active']
    assert c.get(path,params={'q':'PUNE','stage':'Preparing'}).json()['total']==12
    assert c.get(path,params={'q':"' OR 1=1 --"}).json()['total']==0
    assert c.get(path,params={'q':'%'}).json()['total']==0
    assert c.get(path,params={'limit':51}).status_code==422
    assert c.get(path,params={'stage':'unknown'}).status_code==422
