"""Optional browser smoke test. Requires Playwright and installed Edge."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from run_all import start_server

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    proc, url = start_server(str(Path(tmp) / "browser.db"), Path(tmp) / "server.log")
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
        special = '  مرحبا "Hi" {x} | \\ \\n \\t\nsecond line  '
        a.fill("#message-input", special)
        a.click("#send-button")
        b.click('[data-key="u:alice"]')
        assert b.locator("#messages .body").first.text_content() == special
        b.fill("#message-input", special)
        b.press("#message-input", "Control+Enter")
        assert a.locator("#messages .body").nth(1).text_content() == special
        assert c.locator("#messages .body").count() == 0
        # A healthy idle SSE stream must survive its first expiry deadline.
        def streams():
            return a.request.get(url + "/stats").json()["connection_list"]

        sse_id = next(s["id"] for s in streams() if s["protocol"] == "sse")
        a.wait_for_timeout(8500)
        assert any(s["id"] == sse_id for s in streams())
        # Recover both protocols without refreshing or tapping the receiver.
        for sender, receiver in ((a, b), (b, a)):
            before = receiver.locator("#messages .body").count()
            receiver.context.set_offline(True)
            receiver.wait_for_selector("#status.offline", state="attached")
            batch = [f"offline {before}-{i}" for i in range(3)]
            for body in batch:
                sender.fill("#message-input", body)
                sender.click("#send-button")
            sender.wait_for_function("!document.querySelector('.msg.pending')")
            assert receiver.locator("#messages .body").count() == before
            assert len(streams()) == 2
            receiver.context.set_offline(False)
            receiver.locator("#messages .body").nth(before + 2).wait_for()
            assert receiver.locator("#messages .body").all_text_contents()[before:] == batch
            receiver.wait_for_selector("#status.online", state="attached")
        for phone in (a, b):
            phone.click("#back-button")
        a.click("#new-group-button")
        a.fill("#dialog-name", "Team")
        for name in ("bobby", "carol"):
            a.check(f'#dialog-users input[value="{name}"]')
        a.click("#dialog-ok")
        for page in (b, c):
            page.click("#group-list li")
        a.context.set_offline(True)
        a.wait_for_selector("#status.offline", state="attached")
        b.fill("#message-input", "group test")
        b.click("#send-button")
        c.locator("#messages .body").filter(has_text="group test").wait_for()
        a.context.set_offline(False)
        for page in pages:
            page.locator("#messages .msg").filter(has_text="group test").wait_for()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert c.is_visible("#sidebar")
        b.reload()
        b.click("#group-list li")
        b.locator("#messages .msg").filter(has_text="group test").wait_for()
        assert not errors, errors
        assert b.locator("#messages .body").all_text_contents() == ["group test"]
        print("PASS accounts, exact multiline text, WS/SSE recovery, offline group, width, reload")
        browser.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)
