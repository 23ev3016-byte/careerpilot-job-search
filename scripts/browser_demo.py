"""Chromium journey through the public demo. Starts the real demo server; no external actions."""
import os, re, socket, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def run():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if k not in ('RENDER_EXTERNAL_URL', 'CAREERPILOT_PUBLIC_ORIGIN')}
    server = subprocess.Popen([sys.executable, 'scripts/demo_server.py'], cwd=ROOT, env={**env, 'PORT': str(port)}, stdout=subprocess.DEVNULL)
    base = f'http://127.0.0.1:{port}'
    try:
        for _ in range(80):
            try:
                urllib.request.urlopen(base + '/api/health', timeout=1).close()
                break
            except OSError:
                time.sleep(.25)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
            page, errors = browser.new_page(viewport={'width': 1440, 'height': 900}), []
            page.on('pageerror', lambda error: errors.append(str(error)))
            shots = os.getenv('CAPTURE_DIR')
            page.goto(base)
            if shots: page.screenshot(path=shots + '/demo-start.png')
            page.get_by_role('button', name='Open the live demo').click()
            expect(page).to_have_url(re.compile('/workspace'))
            expect(page.locator('#demoBanner')).to_be_visible()
            expect(page.locator('#welcome')).to_contain_text('Demo Candidate')
            expect(page.locator('#accountLink')).to_be_hidden()
            if shots: page.screenshot(path=shots + '/demo-dashboard.png')
            page.locator('[data-id=discover]').click()
            expect(page.locator('#jobs article')).not_to_have_count(0)
            expect(page.locator('#jobs')).to_contain_text('Payment language detected')
            if shots: page.screenshot(path=shots + '/demo-discover.png')
            page.set_viewport_size({'width': 390, 'height': 900})
            expect(page.locator('#menu')).to_have_attribute('aria-expanded', 'false')
            for route in ('dashboard', 'discover', 'applications', 'outreach', 'practice', 'analytics', 'profile'):
                if not page.locator('#rail').is_visible():
                    page.locator('#menu').click()
                page.locator(f'[data-id={route}]').click()
                expect(page.locator('#' + route)).to_be_visible()
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), route
            assert not errors, errors
            browser.close()
    finally:
        server.terminate()
        server.wait(10)
    print('Demo browser journey passed')


if __name__ == '__main__': run()
