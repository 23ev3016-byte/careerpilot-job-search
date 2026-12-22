"""Real Chromium UI smoke test using a mocked job provider; no external actions."""
import os, socket, tempfile, threading, time, sys
from pathlib import Path
from unittest.mock import patch
import uvicorn
from playwright.sync_api import sync_playwright, expect
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
def run():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['CAREERPILOT_DB']=str(Path(tmp)/'browser.sqlite3')
        import workspace as w
        job={'id':'greenhouse:example:1','company':'example','title':'Graduate Engineer','location':'India','description':'Python and SQL','url':'https://example.com/job','source':'greenhouse','score':80,'matched':['Python'],'missing':['SQL']}
        sock=socket.socket()
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(w.app,host='127.0.0.1',port=port,log_level='error',access_log=False))
        thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
        with patch('workspace.search_jobs',return_value={'jobs':[job],'fetched':1,'errors':[]}):
            thread.start()
            try:
                deadline=time.monotonic()+15
                while not server.started and time.monotonic()<deadline:time.sleep(.05)
                assert server.started,'Server failed to start'
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
                    page=browser.new_page()
                    errors=[]
                    page.on('pageerror',lambda error:errors.append(str(error)))
                    page.goto(f'http://127.0.0.1:{port}/workspace')
                    page.locator('[data-id=profile]').click()
                    expect(page.locator('#profile')).to_be_visible()
                    expect(page.locator('#welcome')).not_to_be_empty()
                    page.locator('#cv').set_input_files({'name':'cv.txt','mimeType':'text/plain','buffer':b'Python and SQL'})
                    page.locator('#upload button').click()
                    expect(page.locator('#skills')).to_have_value('Python, SQL')
                    page.locator('#name').fill('Browser test')
                    page.locator('#role').fill('Engineer')
                    page.get_by_text('Search sources and advanced board settings',exact=True).click()
                    page.locator('#boards').fill('greenhouse:example')
                    page.get_by_text('Compare a target job description',exact=True).click()
                    page.locator('#setupJD').fill('Python and Java')
                    page.locator('#checkJD').click()
                    expect(page.locator('#jdResult')).to_contain_text('Python')
                    expect(page.locator('#jdResult')).to_contain_text('SQL')
                    with page.expect_response(lambda r:r.url.endswith('/api/workspace/profile') and r.request.method=='PUT') as response:
                        page.locator('#setupFind').click()
                    assert response.value.ok
                    expect(page.locator('#discover')).to_be_visible()
                    expect(page.locator('#jobs')).to_contain_text('Graduate Engineer')
                    page.locator('#query').fill('India')
                    expect(page.locator('#jobs article')).to_have_count(1)
                    page.locator('#scoreFilter').select_option('85')
                    expect(page.locator('#jobs article')).to_have_count(0)
                    page.locator('#rememberSearch').click()
                    page.locator('#scoreFilter').select_option('0')
                    expect(page.locator('#jobs article')).to_have_count(1)
                    page.locator('#restoreSearch').click()
                    expect(page.locator('#scoreFilter')).to_have_value('85')
                    expect(page.locator('#jobs article')).to_have_count(0)
                    page.locator('#scoreFilter').select_option('0')
                    page.locator('#query').fill('')
                    page.locator('#prepareReview').click()
                    expect(page.locator('#queueResult')).to_contain_text('1 jobs saved')
                    page.get_by_role('button',name='Applications',exact=True).click()
                    expect(page.locator('#apps')).to_contain_text('Graduate Engineer')
                    page.get_by_role('button',name='Outreach',exact=True).click()
                    expect(page.locator('#selfTest')).to_be_disabled()
                    page.locator('[data-id=applications]').click()
                    page.locator('#apps textarea').fill('Synthetic note')
                    page.locator('#appQuery').fill('no match')
                    expect(page.locator('#apps textarea')).to_have_count(0)
                    page.locator('#appQuery').fill('')
                    expect(page.locator('#apps textarea')).to_have_value('Synthetic note')
                    page.locator('#apps select').select_option('Preparing')
                    page.locator('#apps button',has_text='Update status').click()
                    expect(page.locator('#apps > div > h3')).to_have_text('Preparing')
                    expect(page.locator('#apps textarea')).to_have_value('Synthetic note')
                    page.locator('[data-id=advanced]').click()
                    page.locator('#advancedJob').select_option(job['id'])
                    page.locator('#evidenceResume').set_input_files({'name':'a.txt','mimeType':'text/plain','buffer':b'Python'})
                    page.locator('#advanced details').first.locator('summary').click()
                    page.locator('#alternate').set_input_files({'name':'b.txt','mimeType':'text/plain','buffer':b'Python and SQL'})
                    page.locator('#compare').click()
                    expect(page.locator('#comparison')).to_contain_text('100%')
                    page.locator('[data-id=dashboard]').click()
                    page.locator('#ask').fill('show strongest matches')
                    page.locator('#ask').press('Enter')
                    expect(page.locator('#answer')).to_contain_text('Graduate Engineer')
                    page.locator('#theme').click()
                    expect(page.locator('body')).to_have_class('dark')
                    page.locator('#theme').click()
                    page.reload()
                    expect(page.locator('#metrics button')).to_have_count(8)
                    for width in [1440,820,390]:
                        page.set_viewport_size({'width':width,'height':900})
                        expect(page.locator("#menu")).to_have_attribute("aria-expanded", "false" if width<=900 else "true")
                        for route in page.locator('nav button').evaluate_all('(bs)=>bs.map(b=>b.dataset.id)'):
                            if not page.locator('#rail').is_visible():
                                page.locator('#menu').click()
                            page.locator(f'[data-id={route}]').click()
                            expect(page.locator('#'+route)).to_be_visible()
                            if route=="analytics":expect(page.locator("#analytics article").first).to_contain_text("scan reports")
                            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), (width,route)
                            if os.getenv('CAPTURE') and route in ('dashboard','discover','applications','profile','practice'):
                                page.screenshot(path=f'docs/screenshots/{route}-{width}.png')
                    if os.getenv('CAPTURE'):
                        page.set_viewport_size({'width':1440,'height':900})
                        page.evaluate("tab('discover')")
                        page.evaluate("state.jobs=Array.from({length:500},(_,i)=>({...state.jobs[0],id:String(i)}));state.latest_job_ids=state.jobs.map(j=>j.id)")
                        print(page.evaluate("Array.from({length:5},()=>{const t=performance.now(); render();document.body.offsetHeight;return performance.now()-t})"))
                        expect(page.locator('#jobs article')).to_have_count(10)
                    assert not errors,errors
                    browser.close()
            finally:
                server.should_exit=True
                thread.join(15)
                sock.close()
if __name__=='__main__':run()
