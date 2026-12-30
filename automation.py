"""Single-use grants for the built-in reservation fixture."""
import asyncio
import multiprocessing
import os
import re
import threading
import time
from typing import Literal
from uuid import UUID

import httpx
import mobile
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool

TARGET = "demo://reservation"
ORIGIN = "https://reservation.invalid"
SCHEMA = """
CREATE TABLE IF NOT EXISTS header_observation (
    result INTEGER PRIMARY KEY REFERENCES result, presence TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS grant_log (token TEXT PRIMARY KEY, item INTEGER REFERENCES revision, mode TEXT, expires INTEGER, capture INTEGER);
CREATE TABLE IF NOT EXISTS automation (
    result INTEGER PRIMARY KEY REFERENCES result, token TEXT UNIQUE,
    mode TEXT, duration_ms INTEGER, image BLOB, expires INTEGER);
"""
fixture = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)


@fixture.get("/availability")
def availability(guests: int):
    return {"decision": "Accept" if 1 <= guests <= 6 else "Reject"}


HTML = """<!doctype html><meta charset=utf-8>
<style>body{font:20px system-ui;margin:40px;color:#242d4e}
input,button{font:inherit;padding:10px;border-radius:8px;border:1px solid #ced3ea}
button{background:#5443cd;color:white}output{display:block;margin-top:20px}</style>
<h2>Reservation · Availability</h2>
<label>Guests <input type=number></label> <button>Check</button><output></output>
<script>
document.querySelector('button').onclick=async()=>{
 const value=document.querySelector('input').value;
 const response=await fetch('/availability?guests='+value);
 document.querySelector('output').textContent=(await response.json()).decision;
};
</script>"""


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: UUID
    mode: Literal["api", "web", "android-mock", "ios-mock", "android-appium", "ios-appium"]
    target: Literal["demo://reservation", "appium://android/reservation", "appium://ios/reservation"]
    consent: StrictBool
    capture: StrictBool = False
    expires: int


def authorize(grant, target, data):
    now = time.time()
    required = TARGET
    if grant.mode.endswith("-appium"):
        required = "appium://" + grant.mode.split("-")[0] + "/reservation"
        try:
            mobile.device(grant.mode)
        except PermissionError:
            raise HTTPException(403) from None
    if (not grant.consent or target != required or grant.target != target or not now < grant.expires <= now + (240 if grant.mode.endswith("-appium") else 90)
            or (grant.capture and grant.mode != "web")):
        raise HTTPException(403)
    value = data.get("inputs", "")
    expected = {"허용": "Accept", "거절": "Reject", "Accept": "Accept", "Reject": "Reject"}
    if not re.fullmatch(r"0|-?[1-9][0-9]{0,15}", value) or data["expected"] not in expected:
        raise HTTPException(422)
    return value, expected[data["expected"]]


OBSERVED_HEADERS = ("content-type", "cache-control", "x-content-type-options")


def observe(response):
    """Persist presence only. Do not retain header values or issue another request."""
    return {name: name in response.headers for name in OBSERVED_HEADERS}


class Scope:
    def __init__(self, mode, value, expires, stop):
        self.query = f"{ORIGIN}/availability?guests={value}"
        self.pending = ([ORIGIN + "/"] if mode == "web" else []) + [self.query]
        self.expires = expires
        self.stop = stop
        self.presence = None

    def check(self):
        if self.stop.is_set() or time.time() >= self.expires:
            raise PermissionError

    def consume(self, method, url):
        self.check()
        if method != "GET" or not self.pending or self.pending[0] != url:
            raise PermissionError
        self.pending.pop(0)


async def execute(mode, value, capture, scope):
    if mode in mobile.MODES:
        return await mobile.run(mode, value, scope)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=fixture), trust_env=False) as client:
        if mode == "api":
            scope.consume("GET", scope.query)
            response = await client.get(scope.query)
            scope.presence = observe(response)
            return response.raise_for_status().json()["decision"], None

        from playwright.async_api import async_playwright
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            try:
                context = await browser.new_context(service_workers="block", offline=True,
                                                    viewport={"width": 720, "height": 320})
                blocked = False

                async def dispatch(route):
                    nonlocal blocked
                    url = route.request.url
                    try:
                        scope.consume(route.request.method, url)
                    except PermissionError:
                        blocked = True
                        await route.abort()
                        return
                    if url == scope.query:
                        response = await client.get(url)
                        scope.presence = observe(response)
                        await route.fulfill(json=response.raise_for_status().json())
                    else:
                        await route.fulfill(content_type="text/html", body=HTML)

                await context.route("**/*", dispatch)
                page = await context.new_page()
                page.set_default_timeout(7000)
                await page.goto(ORIGIN + "/")
                await page.get_by_label("Guests").fill(value)
                await page.get_by_role("button").click()
                await page.wait_for_function("document.querySelector('output').textContent !== ''")
                decision = await page.locator("output").inner_text()
                scope.check()
                if blocked or scope.pending:
                    raise PermissionError
                image = await page.screenshot(mask=[page.locator("input")]) if capture else None
                return decision, image
            finally:
                await browser.close()


async def supervise(mode, value, capture, scope):
    task = asyncio.create_task(execute(mode, value, capture, scope))
    try:
        while not task.done():
            scope.check()
            await asyncio.wait([task], timeout=0.05)
        return await task
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def worker(pipe, stop, grant, value):
    try:
        scope = Scope(grant.mode, value, grant.expires, stop)
        decision, image = asyncio.run(supervise(grant.mode, value, grant.capture, scope))
        pipe.send((decision, image, scope.presence))
    except PermissionError:
        pipe.send(("BLOCKED", None, None))
    except Exception:
        pipe.send(("Runner error", None, None))
    finally:
        pipe.close()


_guard = threading.Lock()
_active = {}


def cancel(pid, token):
    with _guard:
        stop = _active.get((pid, token))
        if stop is None:
            raise HTTPException(404)
        stop.set()


def launch(pid, grant, value, expected):
    ctx = multiprocessing.get_context("spawn")
    stop = ctx.Event()
    key = (pid, grant.token)
    with _guard:
        if _active:
            raise HTTPException(409)
        _active[key] = stop
    start = time.monotonic()
    try:
        reader, writer = ctx.Pipe(duplex=False)
        proc = ctx.Process(target=worker, args=(writer, stop, grant, value))
        with reader, writer:
            proc.start()
            writer.close()
            try:
                deadline = start + (180 if grant.mode.endswith("-appium") else 30)
                while not reader.poll(0.05):
                    if stop.is_set() or time.monotonic() >= deadline:
                        stop.set()
                        break
                if stop.is_set():
                    decision, image = "Stopped or timed out", None
                else:
                    decision, image, presence = reader.recv()
            except EOFError:
                decision, image = "Runner error", None
            finally:
                proc.join(timeout=4)
                if proc.is_alive():
                    proc.kill()
                    proc.join()
                proc.close()
    finally:
        with _guard:
            del _active[key]
    if stop.is_set():
        return "ERROR", "Stopped or timed out", None, None
    if decision == "BLOCKED" or time.time() >= grant.expires:
        return "BLOCKED", "Scope expired or denied", None, None
    if decision not in ("Accept", "Reject"):
        return "ERROR", "Runner error", None, None
    return ("PASS" if decision == expected else "FAIL"), decision, image, presence
