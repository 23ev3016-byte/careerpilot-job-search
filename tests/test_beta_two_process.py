"""Two genuine loopback servers with distinct data and credentials; no live providers."""
from contextlib import ExitStack
import json
import socket
import subprocess
import sys
import time
from pathlib import Path
import sqlite3
import pytest
import requests
from scripts.beta_instance import provision,instance_env

ROOT=Path(__file__).resolve().parents[1]
HEADER={'X-CareerPilot':'local'}

def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        return sock.getsockname()[1]

def launch(stack,root,name):
    p,env=instance_env(root,name)
    log=stack.enter_context((root/name/'test-server.log').open('w+'))
    process=subprocess.Popen([sys.executable,'-m','uvicorn','workspace:app','--host','127.0.0.1','--port',str(p),'--workers','1','--no-access-log','--no-proxy-headers'],cwd=ROOT,env=env,stdout=log,stderr=log)
    def stop():
        if process.poll() is None:
            process.terminate()
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
    stack.callback(stop)
    base=f'http://127.0.0.1:{p}'
    for _ in range(100):
        if process.poll() is not None:break
        try:
            if requests.get(base+'/api/health',timeout=.5).status_code==200:return base
        except requests.RequestException:pass
        time.sleep(.1)
    log.flush();log.seek(0)
    pytest.fail('Fixture server failed to start: '+log.read()[-2000:])

def test_two_process_isolation(tmp_path):
    pa,pb=port(),port()
    while pb==pa:pb=port()
    provision(tmp_path,'alice',pa,'alice-fixture-password')
    provision(tmp_path,'bob',pb,'bob-fixture-password')
    with ExitStack() as stack:
        aa,bb=launch(stack,tmp_path,'alice'),launch(stack,tmp_path,'bob')
        alice=('alice','alice-fixture-password')
        bob=('bob','bob-fixture-password')
        for base,auth in [(aa,alice),(bb,bob)]:
            assert requests.get(base+'/api/workspace',timeout=5).status_code==401
            assert requests.get(base+'/api/workspace',auth=auth,timeout=5).status_code==200
        assert requests.get(bb+'/api/workspace',auth=alice,timeout=5).status_code==401
        assert requests.get(aa+'/api/workspace',auth=bob,timeout=5).status_code==401
        assert requests.put(aa+'/api/workspace/profile',auth=alice,headers={**HEADER,'Origin':bb},json={'name':'blocked'},timeout=5).status_code==403
        for base,auth,name in [(aa,alice,'Alice fixture'),(bb,bob,'Bob fixture')]:
            res=requests.put(base+'/api/workspace/profile',auth=auth,headers=HEADER,json={'name':name,'skills':['Python'],'scheduled':False},timeout=5)
            assert res.status_code==200,res.text
        for tenant in ('alice','bob'):
            db=tmp_path/tenant/'workspace.sqlite3'
            with sqlite3.connect(db) as c:
                c.execute('INSERT INTO jobs(id,data,seen,active) VALUES(?,?,?,1)',('fixture-job',json.dumps({'id':'fixture-job','title':'Engineer','company':'fixture','location':'India'}),'2026-12-23T00:00:00+00:00'))
        res=requests.post(aa+'/api/workspace/application',auth=alice,headers=HEADER,json={'job_id':'fixture-job','status':'Saved','notes':'Alice private note'},timeout=5)
        assert res.status_code==200,res.text
        res=requests.post(aa+'/api/workspace/private-library/resume',auth=alice,headers=HEADER,data={'label':'Alice fixture','confirm':'true','days':'7'},files={'resume':('cv.txt',b'Alice private resume','text/plain')},timeout=5)
        assert res.status_code==200,res.text
        record=res.json()['id']
        own=requests.get(aa+'/api/workspace',auth=alice,timeout=5).json()
        other=requests.get(bb+'/api/workspace',auth=bob,timeout=5).json()
        assert own['profile']['name']=='Alice fixture' and other['profile']['name']=='Bob fixture'
        assert own['applications'][0]['notes']=='Alice private note'
        assert other['applications']==[]
        assert not own['google'] and not other['google']
        assert requests.get(bb+'/api/workspace/private-library',auth=bob,timeout=5).json()['items']==[]
        assert requests.get(bb+'/api/workspace/private-library/'+record+'/download',auth=bob,timeout=5).status_code==404
        assert requests.delete(bb+'/api/workspace/private-library/'+record,auth=bob,headers=HEADER,timeout=5).status_code==404
        assert requests.get(aa+'/api/workspace/private-library/'+record+'/download',auth=alice,timeout=5).text=='Alice private resume'
