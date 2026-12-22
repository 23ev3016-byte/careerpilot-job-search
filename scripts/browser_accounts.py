"""Chromium journey for invited accounts sharing one browser; no external actions."""
import base64, os, re, secrets, socket, sys, tempfile, threading, time
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright, expect
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
PASSWORD = 'browser journey secret'


def run():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        key = Path(tmp) / 'keys' / 'master.key'
        key.parent.mkdir()
        key.write_bytes(base64.urlsafe_b64encode(secrets.token_bytes(32)))
        os.environ.update(CAREERPILOT_ACCOUNTS_DIR=str(Path(tmp) / 'accounts'), CAREERPILOT_MASTER_KEY_FILE=str(key))
        import workspace as w
        import accounts
        accounts.startup()
        codes = {n: accounts.issue_invite(n + '@example.com', 'admin' if n == 'alice' else 'user') for n in ('alice', 'bob')}
        sock = socket.socket()
        sock.bind(('127.0.0.1', 0))
        base = f'http://127.0.0.1:{sock.getsockname()[1]}'
        server = uvicorn.Server(uvicorn.Config(w.app, log_level='error', access_log=False))
        thread = threading.Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started and time.monotonic() < deadline: time.sleep(.05)
            assert server.started, 'Server failed to start'
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
                context = browser.new_context()
                errors = []

                def new_page():
                    page = context.new_page()
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    return page

                def register(page, name):
                    page.goto(base + '/workspace')
                    expect(page).to_have_url(base + '/login')
                    page.get_by_role('button', name='I have an invitation').click()
                    page.locator('#registerEmail').fill(name + '@example.com')
                    page.get_by_label('Invitation code').fill(codes[name])
                    page.locator('#registerPassword').fill(PASSWORD)
                    page.get_by_role('button', name='Create account').click()
                    expect(page.locator('#recoveryCode')).not_to_be_empty()
                    code = page.locator('#recoveryCode').inner_text()
                    page.get_by_role('button', name='I saved it').click()
                    expect(page).to_have_url(re.compile(re.escape(base) + '/workspace(#.*)?$'))
                    expect(page.locator('#welcome')).not_to_be_empty()
                    return code

                def save_name(page, name):
                    page.locator('[data-id=profile]').click()
                    page.locator('#name').fill(name)
                    with page.expect_response(lambda r: r.url.endswith('/api/workspace/profile')) as response:
                        page.locator('#save').click()
                    return response.value.status

                stale = new_page()
                recovery = register(stale, 'alice')
                expect(stale.locator('#accountLink')).to_be_visible()
                expect(stale.locator('#classicLink')).to_be_hidden()
                assert save_name(stale, 'Alice Private') == 200
                stale.evaluate("localStorage.cpFilter='[\"alice search\",\"\",\"0\"]';localStorage.cpTheme='dark'")

                page = new_page()
                page.goto(base + '/account')
                expect(page.locator('#email')).to_have_text('alice@example.com')
                expect(page.locator('#adminPanel')).to_be_visible()
                page.get_by_label('Invite by email address').fill('carol@example.com')
                page.get_by_role('button', name='Create invitation').click()
                expect(page.locator('#inviteCode')).not_to_be_empty()
                for width in (1440, 390):
                    page.set_viewport_size({'width': width, 'height': 900})
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), width
                page.get_by_role('button', name='Sign out', exact=True).click()
                expect(page).to_have_url(base + '/login')
                assert page.evaluate('[localStorage.cpFilter??null,localStorage.cpTheme]') == [None, 'dark']

                register(page, 'bob')
                expect(page.locator('#name')).to_have_value('')
                assert 'Alice Private' not in page.content()
                # Alice's still-open tab now carries Bob's cookie and must not write to his account.
                assert save_name(stale, 'Alice Private') == 409
                page.reload()
                expect(page.locator('#welcome')).not_to_be_empty()
                assert page.evaluate('state.profile.name') == ''

                page.goto(base + '/account')
                expect(page.locator('#adminPanel')).to_be_hidden()
                page.locator('#deletePassword').fill(PASSWORD)
                page.locator('#deleteConfirm').check()
                page.get_by_role('button', name='Delete my account').click()
                expect(page).to_have_url(base + '/login')

                page.get_by_role('button', name='Forgot password').click()
                page.locator('#recoverEmail').fill('alice@example.com')
                page.locator('#recoverCode').fill(recovery)
                page.locator('#recoverPassword').fill('a new browser secret')
                page.get_by_role('button', name='Reset password').click()
                page.get_by_role('button', name='I saved it').click()
                page.locator('#loginEmail').fill('alice@example.com')
                page.locator('#loginPassword').fill('a new browser secret')
                page.get_by_role('button', name='Sign in', exact=True).click()
                expect(page).to_have_url(re.compile(re.escape(base) + '/workspace(#.*)?$'))
                expect(page.locator('#welcome')).to_contain_text('Alice Private')
                if os.getenv('CAPTURE_DIR'):
                    page.goto(base + '/account'); expect(page.locator('#email')).not_to_be_empty()
                    page.screenshot(path=os.environ['CAPTURE_DIR'] + '/account.png', full_page=True)
                    context.clear_cookies(); page.goto(base + '/login')
                    page.screenshot(path=os.environ['CAPTURE_DIR'] + '/login.png')
                assert not errors, errors
                browser.close()
        finally:
            server.should_exit = True
            thread.join(15)
            sock.close()
    print('Account browser journey passed')


if __name__ == '__main__': run()
