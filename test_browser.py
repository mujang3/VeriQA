import json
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

    def test_trace(self):
        with tempfile.TemporaryDirectory() as directory, server(directory), sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page()
            page.set_default_timeout(4500)
            page.goto(URL)

            def click(name):
                page.get_by_role("button", name=name, exact=True).first.click()

            def save(**values):
                for key, value in values.items():
                    page.locator(f'[name="{key}"]').fill(value)
                click("저장")
                expect(page.locator("dialog")).not_to_be_visible()

            click("새 프로젝트")
            save(name="예약")
            for title in ("취소", "인원"):
                click("요구사항 등록")
                save(title=title, acceptance="1~6")
            click("경계값 생성")
            save(low="1", high="6")
            expect(page.locator("article")).to_have_count(6)
            click("검토 및 승인")
            expect(page.locator("dialog")).to_contain_text("EP above")
            click("승인")
            click("추적표")
            click("계획 확정")
            expect(page.locator(".stats")).to_contain_text("1/2 · 50%")
            expect(page.get_by_text("연결된 승인 사례 없음")).to_be_visible()

            def export(fmt):
                click("시험 보고서")
                with page.expect_download() as download:
                    click(fmt+" 저장")
                text = download.value.path().read_text(encoding="utf-8")
                click("닫기")
                self.assertNotIn("sensitive-marker", text)
                self.assertNotIn("예약됨", text)
                return text

            initial = json.loads(export("JSON"))
            self.assertEqual(initial["metrics"]["pass"]["denominator"], 0)
            self.assertEqual(initial["counts"]["TODO"], 1)
            click("테스트케이스")
            click("결과 기록")
            page.locator('[name="status"]').select_option("FAIL")
            save(actual="예약됨", environment="local")
            click("결함 등록")
            save(evidence="sensitive-marker@example.org")
            click("재시험")
            page.locator('[name="status"]').select_option("PASS")
            save(actual="거절됨")
            click("결함 종료")
            expect(page.get_by_text("CLOSED")).to_be_visible()
            click("추적표")
            expect(page.locator(".stats article").nth(2)).to_contain_text("1/1 · 100%")
            page.locator("summary").click()
            expect(page.get_by_text("예약됨")).to_be_visible()
            expect(page.get_by_text("재시험 D-1")).to_be_visible()
            report = json.loads(export("JSON"))
            self.assertEqual(report["metrics"]["coverage"], {"numerator": 1, "denominator": 2})
            self.assertEqual(report["metrics"]["pass"], {"numerator": 1, "denominator": 1})
            self.assertEqual([r["status"] for r in report["history"]], ["PASS", "FAIL"])
            self.assertTrue(report["defects"][0]["closed"])
            html = export("HTML")
            self.assertIn("1/2 · 50%", html)
            self.assertIn("FAIL", html)
            self.assertNotIn("<script", html)
            click("계획 확정")
            expect(page.locator(".stats article").nth(1)).to_contain_text("0/1")
            click("시험 기록")
            click("결과 기록")
            page.locator('[name="status"]').select_option("FAIL")
            save(actual="다시 예약됨")
            click("추적표")
            expect(page.get_by_text("직전 계획 대비 회귀", exact=False)).to_contain_text("PASS → FAIL · 1")
            second = json.loads(export("JSON"))
            self.assertEqual(second["counts"]["FAIL"], 1)
            self.assertEqual(second["regressions"], [report["cases"][0]["id"]])
            page.get_by_label("계획", exact=True).select_option("1")
            self.assertEqual(json.loads(export("JSON")), report)
            browser.close()

    def test_automatic(self):
        with tempfile.TemporaryDirectory() as directory, server(directory), sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page()
            page.set_default_timeout(15000)
            page.goto(URL)

            def click(name):
                page.get_by_role("button", name=name, exact=True).first.click()

            def save(**values):
                for key, value in values.items():
                    page.locator(f'[name="{key}"]').fill(value)
                click("저장")
                expect(page.locator("dialog:visible")).not_to_be_visible()

            click("새 프로젝트")
            save(name="예약", target="demo://reservation")
            click("요구사항 등록")
            save(title="인원", acceptance="1~6")
            click("경계값 생성")
            save(low="1", high="6")
            click("검토 및 승인")
            click("승인")
            click("추적표")
            click("계획 확정")
            expect(page.locator(".stats")).to_be_visible()
            click("테스트케이스")
            click("자동 시험")
            page.locator('[name="mode"]').select_option("web")
            page.locator('[name="consent"]').check()
            page.locator('[name="capture"]').check()
            click("실행 시작")
            expect(page.locator("article").get_by_text("PASS", exact=True)).to_be_visible(timeout=35000)
            image = page.request.get(URL + "/api/evidence/1")
            self.assertEqual(image.body()[:8], b"\x89PNG\r\n\x1a\n")
            click("테스트케이스")
            click("자동 시험")
            page.locator('[name="mode"]').select_option("web")
            page.locator('[name="consent"]').check()
            click("실행 시작")
            page.wait_for_timeout(300)
            click("시험 중지")
            expect(page.locator("article").get_by_text("ERROR", exact=True)).to_be_visible(timeout=15000)
            self.assertEqual(page.request.get(URL + "/api/evidence/2").status, 404)
            click("추적표")
            click("시험 보고서")
            dialog = page.get_by_role("dialog")
            expect(dialog).to_contain_text("content-type · 있음")
            expect(dialog).to_contain_text("cache-control · 없음 (검토)")
            expect(dialog).to_contain_text("#2 · 미관측")
            browser.close()

    def test_suggestions(self):
        with tempfile.TemporaryDirectory() as directory, server(directory), sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width": 390, "height": 844})
            page.set_default_timeout(8000)
            requests = []
            page.on("request", lambda r: requests.append(r.url))
            page.goto(URL)

            def click(name):
                page.get_by_role("button", name=name, exact=True).first.click()

            click("새 프로젝트")
            page.locator('[name="name"]').fill("예약")
            click("저장")
            click("요구사항 등록")
            page.locator('[name="title"]').fill("user@example.org")
            page.locator('[name="acceptance"]').fill("1~6")
            click("저장")
            click("AI 제안")
            page.locator('[name="provider"]').select_option("ollama")
            page.get_by_text("로컬 모델 설정 방법").click()
            expect(page.get_by_text("VERIQA_OLLAMA_MODEL", exact=False)).to_be_visible()
            page.locator('[name="provider"]').select_option("demo")
            click("요청 미리보기")
            expect(page.locator(".model-summary")).to_contain_text("sample-v1")
            expect(page.get_by_text("미리보기 유효 시간 3분")).to_be_visible()
            page.get_by_role("checkbox").check()
            click("다시 설정")
            click("요청 미리보기")
            expect(page.get_by_role("checkbox")).not_to_be_checked()
            expect(page.get_by_role("dialog")).to_contain_text("[REDACTED]")
            expect(page.get_by_role("dialog")).not_to_contain_text("user@example.org")
            click("초안 생성")
            self.assertFalse(any("/propose/" in url for url in requests))
            page.get_by_role("checkbox").check()
            page.locator('[name="provider"]').select_option("openai")
            expect(page.get_by_role("checkbox")).to_have_count(0)
            click("닫기")
            click("AI 제안")
            click("요청 미리보기")
            expect(page.get_by_role("checkbox")).not_to_be_checked()
            page.get_by_role("checkbox").check()
            click("초안 생성")
            expect(page.get_by_text("인수 기준 확인", exact=False)).to_be_visible()
            click("검토 및 승인")
            expect(page.get_by_role("dialog")).to_contain_text("demo · 모의 제안")
            self.assertEqual(sum("/propose/" in url for url in requests), 1)
            self.assertTrue(all(url.startswith(URL+"/") for url in requests))
            browser.close()

    def test_mobile(self):
        from mobile import PAGE as fixture
        with tempfile.TemporaryDirectory() as directory, server(directory), sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True)
            page.set_default_timeout(10000)
            # Check the bundled page independently of Appium URL navigation.
            page.set_content(fixture)
            for value, expected in [("1", "Accept"), ("6", "Accept"), ("7", "Reject")]:
                page.locator("#guests").fill(value)
                page.locator("#check").click()
                expect(page.locator("#decision")).to_have_text(expected)

            page.goto(URL)

            def click(name):
                page.get_by_role("button", name=name, exact=True).first.click()

            click("새 프로젝트")
            page.locator('[name="name"]').fill("예약")
            page.locator('[name="target"]').fill("demo://reservation")
            click("저장")
            click("요구사항 등록")
            page.locator('[name="title"]').fill("인원")
            page.locator('[name="acceptance"]').fill("1~6")
            click("저장")
            click("경계값 생성")
            page.locator('[name="low"]').fill("1")
            page.locator('[name="high"]').fill("6")
            click("저장")
            click("검토 및 승인")
            click("승인")
            click("추적표")
            click("계획 확정")
            expect(page.locator(".stats")).to_be_visible()
            for mode in ("android-mock", "ios-mock"):
                click("테스트케이스")
                click("자동 시험")
                consent = page.locator('[name="consent"]')
                consent.check()
                page.locator('[name="mode"]').select_option(mode)
                expect(consent).not_to_be_checked()
                consent.check()
                click("실행 시작")
                expect(page.get_by_text(mode.upper(), exact=False)).to_be_visible(timeout=30000)
                expect(page.locator("article").first).to_contain_text("PASS")
            click("추적표")
            expect(page.locator(".stats article").nth(1)).to_contain_text("0/1")
            browser.close()

    def test_onboarding(self):
        with tempfile.TemporaryDirectory() as directory, server(directory), sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            page = browser.new_page(viewport={"width": 360, "height": 780})
            page.goto(URL)
            def click(name):
                page.get_by_role("button", name=name, exact=True).first.click()

            click("실습 프로젝트 만들기")
            expect(page.locator("article")).to_have_count(6)
            click("프로젝트")
            expect(page.locator(".overview b")).to_have_text(["1", "6", "0", "0"])
            self.assertTrue(page.evaluate("document.body.scrollWidth <= innerWidth"))
            click("테스트케이스")
            click("검토 및 승인")
            click("승인")
            click("결과 기록")
            page.locator('[name="status"]').select_option("FAIL")
            page.locator('[name="actual"]').fill("synthetic")
            click("저장")
            page.get_by_label("판정 필터").select_option("PASS")
            expect(page.get_by_text("검색 결과가 없습니다")).to_be_visible()
            page.get_by_label("판정 필터").select_option("FAIL")
            expect(page.locator("article")).to_contain_text("synthetic")
            browser.close()
