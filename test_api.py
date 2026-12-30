import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app import app

origin = "http://127.0.0.1:8000"
req = dict(kind="R", title="예약", category="functional", acceptance="1~6")
case = dict(kind="C", title="7명", priority="P1", steps="예약", expected="거절")
result = dict(status="FAIL", actual="예약됨")


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, VERIQA_DB=temp.name + "/test.db")
        env.start()
        self.addCleanup(env.stop)
        self.api = TestClient(app, base_url=origin, headers={"Origin": origin, "X-VeriQA": "1"})
        self.addCleanup(self.api.close)
        self.post("projects", {"name": "A"})
        self.post("1/items", req)
        self.post("1/items", dict(case, req=1))

    def post(self, path, body=None, code=200):
        response = self.api.post("/api/" + path, json=body)
        self.assertEqual(response.status_code, code, response.text)

    def test_revisions(self):
        self.post("1/run/2", result, 409)
        self.post("1/approve/2")
        self.post("1/run/2", result)
        self.post("1/items", dict(case, req=1, previous=2))
        self.post("1/run/2", result, 409)
        self.post("1/run/3", result, 409)
        self.post("1/approve/3")
        self.post("1/items", dict(req, previous=1, acceptance="1~8"))
        self.post("1/run/3", result, 409)
        self.post("1/approve/3", None, 409)
        self.post("1/items", dict(case, previous=3, req=4, expected="허용"))
        self.post("1/approve/5")
        self.post("1/run/5", dict(result, status="PASS"))
        with TestClient(app, base_url=origin) as client:
            data = client.get("/api").json()
            self.assertEqual([r["item"] for r in data["runs"]], [5, 2])
            self.assertEqual(len(data["items"]), 5)

    def test_isolation(self):
        self.post("projects", {"name": "B"})
        self.post("2/items", dict(case, req=1), 409)
        self.post("2/approve/2", None, 409)
        self.post("projects?pid=1", {"name": "A", "archived": True})
        self.post("1/items", req, 409)
        self.post("projects?pid=1", {"name": "A"})
        self.post("1/items", req)

    def test_validation(self):
        self.post("1/items", dict(case, req=1, expected=" "), 422)
        for headers in [{"Origin": "https://example.org"}, {"X-VeriQA": ""}, {"Host": "example.org"}]:
            self.assertEqual(self.api.post("/api/projects", headers=headers).status_code, 403)

    def test_boundaries(self):
        for low, high in [(6, 1), (1.5, 2), (True, 1)]:
            self.post("1/generate/1", dict(low=low, high=high), 422)
        self.post("1/generate/1", dict(low=1, high=6))
        self.post("1/generate/1", dict(low=1, high=6))
        import json
        items = self.api.get("/api").json()["items"][:-2]
        drafts = [json.loads(i["data"]) for i in reversed(items)]
        self.assertEqual([d["inputs"] for d in drafts], list("012567"))
        self.assertEqual([d["expected"] for d in drafts], ["거절"] + ["허용"] * 4 + ["거절"])
        self.assertFalse(any(i["approved"] for i in items))
        self.post("1/generate/1", dict(low=3, high=3))
        rows = self.api.get("/api").json()["items"]
        self.assertEqual(len(rows), 11)
        self.assertIn("min+0, max+0", json.loads(rows[1]["data"])["rationale"])

    def test_snapshot(self):
        self.post("1/plans", None, 409)
        self.post("1/approve/2")
        self.post("1/items", dict(req, title="취소"))
        self.post("1/plans")
        self.post("1/run/2", result)
        self.post("1/items", dict(req, previous=1))
        data = self.api.get("/api").json()
        self.assertEqual({v["item"] for v in data["scope"]}, {1, 2, 3})
        self.assertEqual(data["runs"][0]["plan"], 1)

    def test_retest(self):
        report = dict(severity="S1", reproduction="7명")
        self.post("1/approve/2")
        self.post("1/plans")
        self.post("1/run/2", result)
        self.post("projects", dict(name="B"))
        self.post("2/failures/1", report, 409)
        self.post("1/failures/1", report)
        self.post("1/failures/1", report, 409)
        self.post("1/close/1", None, 409)
        self.post("1/plans")
        self.post("1/run/2", dict(result, defect=99), 409)
        self.post("1/run/2", dict(status="PASS", actual="거절", defect=1))
        self.post("1/failures/2", report, 409)
        self.post("2/close/1", None, 409)
        self.post("1/close/1")
        self.post("1/run/2", dict(result, defect=1), 409)
        data = self.api.get("/api").json()
        self.assertEqual([r["plan"] for r in data["runs"]], [1, 1])
        self.assertTrue(data["defects"][0]["closed"])

    def test_grants(self):
        import time
        import uuid
        grant = dict(token=str(uuid.uuid4()), target="demo://reservation", consent=True,
                     mode="api", expires=int(time.time()) + 60)
        path = "1/automatic/3"
        self.post("1/items", dict(case, req=1, inputs="7"))
        self.post(path, grant, 409)
        self.post("1/approve/3")
        self.post(path, grant, 403)
        self.post("projects?pid=1", dict(name="A", target=grant["target"]))
        self.post(path, dict(grant, consent=False), 403)
        self.post(path, dict(grant, expires=1), 403)
        self.post(path, dict(grant, target="https://example.org"), 422)
        self.post(path, dict(grant, capture=True), 403)
        self.post(path, grant)
        self.post(path, grant, 409)
        self.post("1/items", dict(case, req=1, inputs="2"))
        self.post("1/approve/4")
        self.post("1/automatic/4", dict(grant, token=str(uuid.uuid4())))
        rows = self.api.get("/api").json()["runs"]
        self.assertEqual([r["status"] for r in rows], ["FAIL", "PASS"])
        import json
        for row in rows:
            self.assertEqual(json.loads(row["presence"]), {"content-type": True, "cache-control": False, "x-content-type-options": False})
        self.assertEqual(self.api.get("/api/evidence/1").status_code, 404)

    def test_request_budget(self):
        import time
        import threading
        from automation import Scope
        stop = threading.Event()
        scope = Scope("api", "7", time.time()+60, stop)
        for method, url in [("POST", scope.query), ("GET", "https://example.org"),
                            ("GET", scope.query+"0")]:
            with self.assertRaises(PermissionError):
                scope.consume(method, url)
        scope.consume("GET", scope.query)
        with self.assertRaises(PermissionError):
            scope.consume("GET", scope.query)
        stop.set()
        with self.assertRaises(PermissionError):
            scope.check()

    def test_concurrent_and_expired(self):
        import time
        import threading
        import uuid
        import automation
        from fastapi import HTTPException
        grant = automation.Grant(token=uuid.uuid4(), target=automation.TARGET,
                                 consent=True, mode="api", expires=int(time.time())+60)
        stop = threading.Event()
        with patch.dict(automation._active, {(1, grant.token): stop}):
            with self.assertRaises(HTTPException) as conflict:
                automation.launch(2, grant, "1", "Accept")
            self.assertEqual(conflict.exception.status_code, 409)
            self.post(f"2/stop/{grant.token}", None, 404)
            self.assertFalse(stop.is_set())
            self.post(f"1/stop/{grant.token}")
            self.assertTrue(stop.is_set())
        expired = automation.Scope("api", "1", 0, threading.Event())
        with self.assertRaises(PermissionError):
            expired.consume("GET", expired.query)

    def preview(self, provider="demo", req_id=1):
        response = self.api.post(f"/api/1/preview/{req_id}", json=dict(provider=provider, lang="ko"))
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_consent(self):
        with patch("proposals.chat") as chat:
            token = self.preview()["token"]
            self.post("1/propose/1", dict(token=token, consent=False), 403)
            self.post("1/propose/1", dict(token=token, consent=True), 403)
            token = self.preview()["token"]
            self.post("1/propose/1", dict(token=token, consent=True, body={}), 422)
            self.post("1/items", dict(req, previous=1))
            self.post("1/propose/1", dict(token=token, consent=True), 409)
            chat.assert_not_awaited()

    def test_provider_contract(self):
        import json
        import httpx
        from proposals import sample
        from unittest.mock import AsyncMock
        self.post("1/items", dict(req, title="user@example.org", acceptance="token=hidden"))
        for provider in ["openai", "ollama"]:
            with self.subTest(provider=provider), patch.dict(os.environ, {
                "VERIQA_OPENAI_KEY": "fake-test-value",
                "VERIQA_OPENAI_MODEL": "model-a", "VERIQA_OLLAMA_MODEL": "model-b",
            }):
                preview = self.preview(provider, 3)
                for sensitive in ("hidden", "user@example.org", "fake-test-value"):
                    self.assertNotIn(sensitive, str(preview))
                message = dict(content=sample(preview["body"]))
                body = {"message": message} if provider == "ollama" else {"choices": [{"message": message}]}
                response = httpx.Response(200, stream=httpx.ByteStream(json.dumps(body).encode()))
                async def reply(request):
                    self.assertEqual(str(request.url), preview["destination"])
                    self.assertEqual(json.loads(request.content), preview["body"])
                    self.assertEqual("authorization" in request.headers, provider == "openai")
                    response.request = request
                    return response
                with patch.object(httpx.AsyncHTTPTransport, "handle_async_request",
                                  new=AsyncMock(side_effect=reply)) as send:
                    consent = dict(token=preview["token"], consent=True)
                    self.post("1/propose/3", consent)
                    self.post("1/propose/3", consent, 403)
                    send.assert_awaited_once()
                draft = self.api.get("/api").json()["items"][0]
                self.assertFalse(draft["approved"])
                self.assertEqual(draft["req"], 3)
                self.post(f"1/run/{draft['id']}", result, 409)

    def test_invalid_proposals(self):
        import json
        from proposals import sample
        valid = json.loads(sample(self.preview()["body"]))
        row = valid["cases"][0]
        for data in ["not json", "X"*65537, json.dumps(dict(valid, requirement=30)),
                     json.dumps(dict(valid, cases=[row, dict(row, execute=True)])),
                     json.dumps(dict(valid, cases=[dict(row, title="sk-fake")]))]:
            with patch("proposals.chat", return_value=data):
                self.post("1/propose/1", dict(token=self.preview()["token"], consent=True), 502)
        self.assertEqual(len(self.api.get("/api").json()["items"]), 2)

    def test_changed_model(self):
        with patch.dict(os.environ, VERIQA_OLLAMA_MODEL="local"), patch("proposals.chat") as chat:
            token = self.preview("ollama")["token"]
            os.environ["VERIQA_OLLAMA_MODEL"] = "other"
            self.post("1/propose/1", dict(token=token, consent=True), 409)
            chat.assert_not_awaited()

    def test_passive_headers(self):
        import httpx
        from automation import observe
        response = httpx.Response(200, headers={"Cache-Control": "private", "Set-Cookie": "secret",
                                                "X-Content-Type-Options": "nosniff"})
        self.assertEqual(observe(response), {"content-type": False, "cache-control": True,
                                            "x-content-type-options": True})
        self.post("1/approve/2")
        self.post("1/run/2", result)
        self.assertIsNone(self.api.get("/api").json()["runs"][0]["presence"])

    def test_safari_simulator_binding(self):
        import mobile
        with patch.dict("os.environ", VERIQA_IOS_UDID="test-device", VERIQA_IOS_SIMULATOR_SAFARI="1"):
            caps = mobile.capabilities("ios-appium")
            self.assertEqual(caps["appium:automationName"], "Safari")
            self.assertIs(caps["safari:useSimulator"], True)
            self.assertEqual(caps["safari:deviceUDID"], "test-device")
            self.assertNotIn("safari:deviceUDID", mobile.capabilities("ios-mock"))

    def test_mobile_mock_results(self):
        self.post("projects?pid=1", dict(name="A", target="demo://reservation"))
        import time
        import uuid
        self.post("1/items", dict(case, req=1, inputs="7"))
        self.post("1/approve/3")
        self.post("1/plans")
        for mode in ("android-mock", "ios-mock"):
            grant = dict(token=str(uuid.uuid4()), consent=True, mode=mode,
                         target="demo://reservation", expires=int(time.time()) + 60)
            self.post("1/automatic/3", dict(grant, capture=True), 403)
            self.post("1/automatic/3", grant)
        runs = self.api.get("/api").json()["runs"]
        self.assertEqual([r["mode"] for r in runs], ["ios-mock", "android-mock"])
        for run in runs:
            self.assertEqual((run["status"], run["actual"]), ("PASS", "Reject"))
            self.assertIsNone(run["plan"])
            self.assertIsNone(run["presence"])
            self.assertFalse(run["evidence"])

    def test_device_scope(self):
        import time
        import uuid
        import automation
        for platform in ["ios", "android"]:
            target = f"appium://{platform}/reservation"
            grant = automation.Grant(token=uuid.uuid4(), consent=True, mode=platform+"-appium",
                                     target=target, expires=int(time.time())+60)
            from fastapi import HTTPException
            with patch.dict(os.environ, {f"VERIQA_{platform.upper()}_UDID": ""}):
                with self.assertRaises(HTTPException):
                    automation.authorize(grant, target, dict(case, inputs="7"))
            with patch.dict(os.environ, {f"VERIQA_{platform.upper()}_UDID": "test-01"}):
                with self.assertRaises(HTTPException):
                    automation.authorize(grant, automation.TARGET, dict(case, inputs="7"))
                self.assertEqual(automation.authorize(grant, target, dict(case, inputs="7")), ("7", "Reject"))


class MobileContract(unittest.IsolatedAsyncioTestCase):
    async def test_appium(self):
        import time
        import threading
        import mobile
        import httpx
        import automation
        for platform, driver in [("android", "UiAutomator2"), ("ios", "XCUITest"), ("ios", "Safari")]:
            for interrupt in (False, True):
                stop = threading.Event()
                mode = platform + "-appium"
                scope = automation.Scope(mode, "6", time.time()+30, stop)
                fixture = mobile.Fixture()
                calls = []

                async def transport(request):
                    import json
                    self.assertEqual(request.url.host, "127.0.0.1")
                    self.assertEqual(request.url.port, 4723)
                    calls.append(request.url.path)
                    if request.url.path == "/session":
                        caps = json.loads(request.content)["capabilities"]["alwaysMatch"]
                        self.assertEqual(caps["appium:automationName"], driver)
                        self.assertEqual(caps["appium:udid"], "test-01")
                        self.assertFalse(caps["appium:fullReset"])
                    if interrupt and request.url.path.endswith("/url"):
                        stop.set()
                    if driver == "Safari" and request.url.path.endswith("/execute/sync"):
                        body = json.loads(request.content)
                        if len(body["args"]) == 3:
                            self.assertEqual(body["args"], [mobile.URL, {mobile.ELEMENT: "guests"}, "6"])
                            self.assertIn("location.href !== arguments[0]", body["script"])
                            fixture.guests = int(body["args"][2])
                            return httpx.Response(200, json={"value": body["args"][2]})
                        self.assertEqual(body["args"], [mobile.URL, {mobile.ELEMENT: "check"}])
                        self.assertIn("location.href !== arguments[0]", body["script"])
                        self.assertEqual(fixture.guests, 6)
                        return httpx.Response(200, json={"value": None})
                    if driver == "Safari" and request.url.path.endswith("/property/textContent"):
                        self.assertEqual(calls[-3], "/session/demo/execute/sync")
                        return httpx.Response(200, json={"value": "Accept"})
                    response = fixture(request)
                    response.request = request
                    return response

                with patch.dict(os.environ, {f"VERIQA_{platform.upper()}_UDID": "test-01",
                                             "VERIQA_IOS_SIMULATOR_SAFARI": "1" if driver == "Safari" else "0"}), patch.object(
                    httpx.AsyncHTTPTransport, "handle_async_request", side_effect=transport
                ):
                    if interrupt:
                        with self.assertRaises(PermissionError):
                            await mobile.run(mode, "6", scope)
                        self.assertEqual(len(calls), 3)
                    else:
                        self.assertEqual(await mobile.run(mode, "6", scope), ("Accept", None))
                        self.assertEqual(len(calls), 9)
                    self.assertTrue(fixture.closed)

    async def test_delayed_mobile_decision(self):
        import threading
        import time
        import automation
        import mobile

        class Delayed(mobile.Fixture):
            reads = 0

            def __call__(self, request):
                import httpx
                if request.url.path.endswith("/text"):
                    self.reads += 1
                    if self.reads == 1:
                        return httpx.Response(200, json={"value": ""})
                return super().__call__(request)

        fixture = Delayed()
        scope = automation.Scope("ios-mock", "7", time.time()+10, threading.Event())
        with patch.object(mobile, "Fixture", return_value=fixture):
            self.assertEqual(await mobile.run("ios-mock", "7", scope), ("Reject", None))
        self.assertEqual(fixture.reads, 2)
        self.assertTrue(fixture.closed)

    async def test_mismatched_device(self):
        import threading
        import time
        import automation
        import mobile
        fixture = mobile.Fixture()
        original = fixture.__call__
        calls = []

        def reply(request):
            import httpx
            calls.append(request.url.path)
            response = original(request)
            if request.url.path == "/session":
                body = response.json()
                body["value"]["capabilities"]["appium:udid"] = "different"
                return httpx.Response(200, json=body)
            return response

        scope = automation.Scope("ios-mock", "1", time.time()+60, threading.Event())
        with patch.object(mobile, "Fixture", return_value=reply):
            with self.assertRaises(PermissionError):
                await mobile.run("ios-mock", "1", scope)
        self.assertEqual(calls, ["/session", "/session/demo"])
        self.assertTrue(fixture.closed)
