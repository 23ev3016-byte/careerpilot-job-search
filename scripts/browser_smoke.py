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
                    browser=pw.chromium.launch()
                    page=browser.new_page()
                    errors=[]
                    page.on('pageerror',lambda error:errors.append(str(error)))
                    page.goto(f'http://127.0.0.1:{port}/workspace')
                    expect(page.locator('#home')).to_be_visible()
                    page.wait_for_function("state !== null")
                    page.get_by_role('button',name='Candidate settings',exact=True).click()
                    expect(page.locator('#profile')).to_be_visible()
                    page.locator('#cv').set_input_files({'name':'cv.txt','mimeType':'text/plain','buffer':b'Python and SQL'})
                    page.locator('#upload button').click()
                    expect(page.locator('#skills')).to_have_value('Python, SQL')
                    page.locator('#name').fill('Browser test')
                    page.get_by_text('Company source configuration',exact=True).click()
                    page.locator('#boards').fill('greenhouse:example')
                    with page.expect_response(lambda r:r.url.endswith('/api/workspace/profile') and r.request.method=='PUT') as response:
                        page.locator('#save').click()
                    assert response.value.ok
                    expect(page.locator('#notice')).to_contain_text('Saved / completed')
                    page.get_by_role('button',name='Discover jobs',exact=True).click()
                    page.locator('#scan').click()
                    expect(page.locator('#jobs')).to_contain_text('Graduate Engineer')
                    page.locator('#jobFilter').fill('no match')
                    expect(page.locator('#jobs .job')).to_be_hidden()
                    expect(page.locator('#jobFilterCount')).to_have_text('No matching records')
                    page.locator('#jobFilter').fill('Graduate')
                    expect(page.locator('#jobs .job')).to_be_visible()
                    page.locator('#prepareReview').click()
                    expect(page.locator('#queueResult')).to_contain_text('1 jobs saved')
                    page.get_by_role('button',name='Applications',exact=True).click()
                    expect(page.locator('#apps')).to_contain_text('Graduate Engineer')
                    page.locator('#appStageFilter').select_option('Applied')
                    expect(page.locator('#apps .job')).to_be_hidden()
                    page.locator('#appStageFilter').select_option('Saved')
                    expect(page.locator('#apps .job')).to_be_visible()
                    page.get_by_role('button',name='Outreach',exact=True).click()
                    expect(page.locator('#selfTest')).to_be_disabled()
                    page.locator('#themeToggle').click()
                    expect(page.locator('html')).to_have_attribute('data-theme','dark')
                    page.locator('#themeToggle').click()
                    for width in [768,390]:
                        page.set_viewport_size({'width':width,'height':844})
                        page.locator('#menuToggle').click()
                        expect(page.locator('#workspaceSidebar')).to_be_visible()
                        page.get_by_role('button',name='Dashboard',exact=True).click()
                        expect(page.locator('#home')).to_be_visible()
                        expect(page.locator('#workspaceSidebar')).to_be_hidden()
                        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                    assert not errors,errors
                    browser.close()
            finally:
                server.should_exit=True
                thread.join(15)
                sock.close()
if __name__=='__main__':run()
