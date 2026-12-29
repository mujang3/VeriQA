import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

URL = "http://127.0.0.1:8000"


@contextmanager
def server(directory):
    # Avoid sending synthetic records to a running user instance.
    with socket.socket() as probe:
        probe.settimeout(0.5)
        if probe.connect_ex(("127.0.0.1", 8000)) == 0:
            raise RuntimeError("Stop the local app before browser tests")

    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app:app", "--log-level", "warning"],
        env={**os.environ, "VERIQA_DB": directory + "/qa.db"},
    )
    try:
        for _ in range(100):
            if process.poll() is not None:
                raise RuntimeError("Server exited")
            try:
                with urlopen(URL, timeout=1):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Server startup timed out")
        yield
    finally:
        process.terminate()
        process.wait(timeout=10)


class Browser(unittest.TestCase):
    def test_offline(self):
        with tempfile.TemporaryDirectory() as directory, sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width": 390, "height": 844})
            page.set_default_timeout(4000)
            external = []
            page.on("request", lambda r: external.append(r.url) if not r.url.startswith(URL + "/") else None)

            def click(name):
                page.get_by_role("button", name=name, exact=True).first.click()

            def save(**values):
                for key, value in values.items():
                    page.locator(f'[name="{key}"]').fill(value)
                click("저장")
                expect(page.locator("dialog")).not_to_be_visible()

            with server(directory):
                page.goto(URL)
                click("새 프로젝트")
                save(name="예약", target="https://example.org")
                click("요구사항 등록")
                save(title="인원", acceptance="1~6")
                click("테스트케이스")
                click("케이스 작성")
                page.locator('[name="req"]').select_option("1")
                save(title="7명", steps="입력", expected="거절")
                click("검토 및 승인")
                click("승인")
                click("결과 기록")
                page.locator('[name="status"]').select_option("FAIL")
                save(actual="예약됨")
                expect(page.get_by_text("예약됨")).to_be_visible()
                click("테마 전환")
                click("EN")
                self.assertTrue(page.evaluate("document.body.scrollWidth <= innerWidth"))
            with server(directory):
                page.set_viewport_size({"width": 1280, "height": 860})
                page.reload()
                click("Test runs")
                expect(page.get_by_text("예약됨")).to_be_visible()
                expect(page.locator("html")).to_have_attribute("data-theme", "dark")
                click("Requirements")
                click("Edit")
                save_button = page.get_by_role("button", name="Save", exact=True)
                page.locator('[name="acceptance"]').fill("1~8")
                save_button.focus()
                page.keyboard.press("Enter")
                expect(page.locator("dialog")).not_to_be_visible()
                click("Test cases")
                expect(page.get_by_text("Relink required", exact=False)).to_be_visible()
                click("Test runs")
                expect(page.get_by_text("예약됨")).to_be_visible()
            self.assertEqual(external, [])
            browser.close()
