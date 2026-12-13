"""Optional browser smoke test. Requires Playwright and installed Edge."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from run_all import start_server, RESULTS

Path(RESULTS).mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    proc, url = start_server(str(Path(tmp) / "browser.db"))
    try:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        pages = []
        errors = []
        for user, width in [("alice", 390), ("bobby", 360), ("carol", 1024)]:
            page = browser.new_page(viewport={"width": width, "height": 780})
            page.set_default_timeout(8000)
            page.on("pageerror", lambda error: errors.append(str(error)))
            pages.append(page)
            page.goto(url)
            page.fill("#username", user)
            page.fill("#password", "testpass")
            page.click("#register-button")
            page.wait_for_selector("#status.online")
        a, b, c = pages
        b.select_option("#protocol", "sse")
        b.wait_for_selector("#status.online")
        a.click('[data-key="u:bobby"]')
        a.fill("#message-input", "hello")
        a.click("#send-button")
        b.click('[data-key="u:alice"]')
        b.locator("#messages .body").filter(has_text="hello").wait_for()
        for phone in (a, b):
            phone.click("#back-button")
        a.click("#new-group-button")
        a.fill("#dialog-name", "Team")
        for name in ("bobby", "carol"):
            a.check(f'#dialog-users input[value="{name}"]')
        a.click("#dialog-ok")
        for page in (b, c):
            page.click("#group-list li")
        b.fill("#message-input", "group test")
        b.click("#send-button")
        for page in pages:
            page.locator("#messages .msg").filter(has_text="group test").wait_for()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert c.is_visible("#sidebar")
        b.reload()
        b.click("#group-list li")
        b.locator("#messages .msg").filter(has_text="group test").wait_for()
        assert not errors, errors
        print("PASS browser accounts, direct, mixed group, width, reload")
        browser.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)
