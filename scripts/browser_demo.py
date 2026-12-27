"""Chromium journey through the public demo. Starts the real demo server; no external actions."""
import os, re, socket, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def drag(page, distance):
    box = page.locator('.swipe-card').bounding_box()
    x, y = box['x'] + box['width'] / 2, box['y'] + 30
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + distance, y, steps=6)
    page.mouse.up()


def swipe_journey(page):
    """Drag, keys, buttons, undo and restore. Each result is read back after a reload."""
    page.locator('#swipeOpen').click()
    card, title, undo = page.locator('.swipe-card'), page.locator('.swipe-card h3'), page.locator('#swipeUndo')
    total = int(page.locator('#swipeCount').inner_text().split()[0])
    assert total >= 3, total
    first = title.inner_text()
    drag(page, 40)
    expect(title).to_have_text(first)
    drag(page, -160)
    expect(page.locator('#swipeStatus')).to_have_text('Skipped: ' + first)
    expect(page.locator('#swipeCount')).to_have_text(f'{total - 1} left to review')
    undo.click()
    expect(title).to_have_text(first)
    drag(page, 160)
    expect(page.locator('#swipeStatus')).to_have_text('Saved: ' + first)
    undo.click()
    expect(title).to_have_text(first)
    page.locator('#swipe').press('ArrowRight')
    expect(page.locator('#swipeCount')).to_have_text(f'{total - 1} left to review')
    second = title.inner_text()
    page.locator('#swipeSkip').click()
    expect(page.locator('#skippedTitle')).to_have_text('Skipped listings (1)')
    page.reload()
    page.locator('[data-id=discover]').click()
    expect(page.locator('#skippedTitle')).to_have_text('Skipped listings (1)')
    expect(page.locator('#jobs')).not_to_contain_text(second)
    page.locator('#swipeOpen').click()
    expect(page.locator('#swipeCount')).to_have_text(f'{total - 2} left to review')
    page.locator('#skippedTitle').click()
    page.get_by_role('button', name='Restore', exact=True).click()
    expect(page.locator('#swipeCount')).to_have_text(f'{total - 1} left to review')
    if os.getenv('CAPTURE_DIR'):
        page.set_viewport_size({'width': 390, 'height': 900})
        card.scroll_into_view_if_needed()
        page.screenshot(path=os.environ['CAPTURE_DIR'] + '/demo-swipe.png')
        page.set_viewport_size({'width': 1440, 'height': 900})
    page.locator('#swipeOpen').click()
    expect(page.locator('#jobs')).to_be_visible()


def apply_journey(page):
    """Resume draft, comparison and record from one window. Nothing is submitted."""
    page.locator('#jobs article').first.get_by_role('button', name='Prepare & apply').click()
    kit = page.locator('#applyKit')
    expect(kit).to_be_visible()
    expect(page.locator('#kitNote')).to_have_value(re.compile('^Dear Hiring Team'))
    expect(page.locator('#kitLinks a').first).to_have_attribute('href', re.compile('^https://'))
    page.locator('#kitResume').click()
    expect(page.locator('#kitStatus')).to_contain_text('Choose a saved resume')
    page.locator('#kitFile').set_input_files({'name': 'cv.txt', 'mimeType': 'text/plain', 'buffer': b'Demo Candidate\nSkills\nPython, SQL, C\nProjects\nBuilt a Python logger'})
    with page.expect_download() as got:
        page.locator('#kitResume').click()
    assert re.fullmatch(r'Resume-[\w-]+\.docx', got.value.suggested_filename), got.value.suggested_filename
    page.locator('#kitCompare').click()
    expect(page.locator('#kitEvidence')).to_contain_text('In your resume')
    assert page.evaluate('document.querySelector("#applyKit").scrollWidth<=innerWidth')
    if os.getenv('CAPTURE_DIR'):
        page.screenshot(path=os.environ['CAPTURE_DIR'] + '/demo-apply.png')
    page.locator('#kitApplied').click()
    expect(page.locator('#kitStatus')).to_contain_text('Enter the confirmation')
    page.locator('#kitReceipt').fill('TEST-1')
    page.locator('#kitApplied').click()
    expect(page.locator('#kitStatus')).to_have_text('Recorded as applied.')
    page.locator('#kitClose').click()
    expect(kit).to_be_hidden()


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
            expect(page.locator('#demoFit .fit.gap')).to_contain_text('You match 6 of 8 skills, but you miss what this job stresses most: AWS')
            expect(page.locator('#demoFit .fit.gap')).to_be_in_viewport()
            expect(page.locator('#welcome')).to_contain_text('Demo Candidate')
            expect(page.locator('#accountLink')).to_be_hidden()
            if shots: page.screenshot(path=shots + '/demo-dashboard.png')
            page.locator('[data-id=discover]').click()
            expect(page.locator('#jobs article')).not_to_have_count(0)
            expect(page.locator('#jobs .fit.gap').filter(has_text='You match 6 of 8 skills')).to_contain_text('AWS (marked as required), Kubernetes (marked as required)')
            if shots:
                page.locator('#jobs .fit.gap').first.scroll_into_view_if_needed()
                page.screenshot(path=shots + '/demo-fit.png')
            page.get_by_role('button', name='Next', exact=True).click()
            expect(page.locator('#jobs')).to_contain_text('Payment language detected')
            if shots: page.screenshot(path=shots + '/demo-discover.png')
            swipe_journey(page)
            apply_journey(page)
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
