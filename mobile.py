"""Mobile web runner for the bundled, offline reservation page only."""
import asyncio
import base64
import json
import os
import re

import httpx

SERVER = "http://127.0.0.1:4723"
ELEMENT = "element-6066-11e4-a52e-4f735466cecf"
PLATFORMS = {
    "android": ("Android", "UiAutomator2", "Chrome"),
    "ios": ("iOS", "XCUITest", "Safari"),
}
MODES = {f"{os_name}-{kind}" for os_name in PLATFORMS for kind in ("mock", "appium")}
PAGE = """<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<style>
body {font: 18px system-ui; padding: 12px}
input,button,output {display:block; font:inherit; margin:12px 0; min-height:48px}
input,button {box-sizing:border-box; width:100%}
</style>
<label>Guests <input id="guests" inputmode="numeric"></label>
<button id="check">Check</button>
<output id="decision"></output>
<script>
document.querySelector('#check').onclick=()=>{
 const n=Number(document.querySelector('#guests').value)
 document.querySelector('#decision').textContent=Number.isInteger(n)&&n>=1&&n<=6?'Accept':'Reject'
}
</script>"""
URL = "data:text/html;base64," + base64.b64encode(PAGE.encode()).decode()


def device(mode):
    platform, kind = mode.split("-")
    if kind == "mock":
        return "synthetic"
    udid = os.getenv(f"VERIQA_{platform.upper()}_UDID", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", udid):
        raise PermissionError
    return udid


def capabilities(mode):
    platform, driver, browser = PLATFORMS[mode.split("-")[0]]
    caps = {"platformName": platform, "browserName": browser, "appium:automationName": driver,
            "appium:udid": device(mode), "appium:noReset": True, "appium:fullReset": False,
            "appium:newCommandTimeout": 45}
    if mode == "ios-appium" and os.getenv("VERIQA_IOS_SIMULATOR_SAFARI") == "1":
        caps.update({"appium:automationName": "Safari", "safari:useSimulator": True,
                     "safari:deviceUDID": caps["appium:udid"]})
    if mode == "android-appium" and os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("VERIQA_CI_DRIVER"):
        caps["appium:chromedriverExecutable"] = os.environ["VERIQA_CI_DRIVER"]
    return caps


class Fixture:
    """In-memory W3C endpoint. No device connection or network fallback."""
    def __init__(self):
        self.guests = None
        self.decision = None
        self.closed = False

    def __call__(self, request):
        path = request.url.path
        data = json.loads(request.content or b"{}")
        value = None
        if path == "/session":
            value = {"sessionId": "demo", "capabilities": data["capabilities"]["alwaysMatch"]}
        elif path == "/session/demo/url" and data["url"] == URL:
            pass
        elif path == "/session/demo/element":
            value = {ELEMENT: data["value"].removeprefix("#")}
        elif path == "/session/demo/element/guests/value":
            self.guests = int(data["text"])
        elif path == "/session/demo/element/check/click":
            self.decision = "Accept" if 1 <= self.guests <= 6 else "Reject"
        elif path == "/session/demo/element/decision/text":
            value = self.decision
        elif request.method == "DELETE" and path == "/session/demo":
            self.closed = True
        else:
            raise ValueError
        return httpx.Response(200, json={"value": value})


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,256}", value) or value in (".", ".."):
        raise ValueError
    return value


async def run(mode, value, scope):
    transport = httpx.MockTransport(Fixture()) if mode.endswith("-mock") else None
    async with httpx.AsyncClient(base_url=SERVER, transport=transport, trust_env=False,
                                 follow_redirects=False, timeout=20) as client:
        async def command(method, path, data=None):
            scope.check()
            response = await client.request(method, path, json=data, timeout=145 if path == "/session" else 20)
            return response.raise_for_status().json()["value"]

        session = await command("POST", "/session", {"capabilities": {"alwaysMatch": capabilities(mode)}})
        root = "/session/" + identifier(session["sessionId"])

        async def element(name):
            found = await command("POST", root + "/element", {"using": "css selector", "value": "#" + name})
            return root + "/element/" + identifier(found[ELEMENT])

        try:
            caps = session["capabilities"]
            expected = capabilities(mode)
            for key in ("platformName", "browserName"):
                if caps[key].lower() != expected[key].lower():
                    raise PermissionError
            for key in ("appium:udid", "udid", "deviceUDID", "safari:deviceUDID"):
                if key in caps and caps[key] != expected["appium:udid"]:
                    raise PermissionError
            await command("POST", root + "/url", {"url": URL})
            guests = await element("guests")
            safari_sim = expected["appium:automationName"] == "Safari"
            if safari_sim:
                entered = await command("POST", root + "/execute/sync", {
                    "script": ("if(location.href !== arguments[0]) throw Error(); "
                               "const input=arguments[1]; input.value=arguments[2]; "
                               "input.dispatchEvent(new Event('input',{bubbles:true})); return input.value;"),
                    "args": [URL, {ELEMENT: guests.rsplit("/", 1)[1]}, value],
                })
                if entered != value:
                    raise ValueError("Simulator input mismatch")
            else:
                await command("POST", guests + "/value", {"text": value, "value": list(value)})
            check = await element("check")
            if safari_sim:
                # SafariDriver can acknowledge a tap while dismissing the keyboard.
                # Only activate the previously located button on the bundled page.
                await command("POST", root + "/execute/sync", {
                    "script": "if(location.href !== arguments[0]) throw Error(); arguments[1].click();",
                    "args": [URL, {ELEMENT: check.rsplit("/", 1)[1]}],
                })
            else:
                await command("POST", check + "/click", {})
            output = await element("decision")
            # Mobile Safari may acknowledge a tap before dispatching the click.
            field = "/property/textContent" if safari_sim else "/text"
            for attempt in range(21):
                decision = await command("GET", output + field)
                if decision or attempt == 20:
                    return decision, None
                await asyncio.sleep(0.1)
        finally:
            # Only teardown is permitted after revocation.
            response = await client.delete(root, timeout=20)
            response.raise_for_status()
