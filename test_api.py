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
