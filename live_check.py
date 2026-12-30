"""Opt-in integration checks on disposable CI runners. Never use a personal device."""
import asyncio
import json
import os
import sys
import tempfile
import threading
import time

import httpx


def model():
    from fastapi.testclient import TestClient
    from app import app

    origin = "http://127.0.0.1:8000"
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["VERIQA_DB"] = tmp + "/check.db"
        with TestClient(app, base_url=origin, headers={"Origin": origin, "X-VeriQA": "1"}) as client:
            def post(path, **data):
                return client.post("/api/" + path, json=data).raise_for_status().json()

            pid = post("projects", name="Synthetic")
            req = post(f"{pid}/items", kind="R", title="Reservation capacity",
                       category="functional", acceptance="Accept exactly 1 to 6 guests. Reject 7 guests.")
            preview = post(f"{pid}/preview/{req}", provider="ollama", lang="en")
            assert preview["destination"] == "http://127.0.0.1:11434/api/chat"
            ids = post(f"{pid}/propose/{req}", consent=True, token=preview["token"])
            rows = [r for r in client.get("/api").json()["items"] if r["id"] in ids]
            assert 1 <= len(rows) == len(ids) <= 5
            assert all(not r["approved"] and r["req"] == req for r in rows)
            assert all(json.loads(r["data"])["rationale"].startswith("ollama · ") for r in rows)
            print(f"Verified {len(rows)} unapproved cases")


async def device(platform):
    import mobile
    import automation
    mode = platform + "-appium"
    for value, expected in [("6", "Accept"), ("7", "Reject")]:
        scope = automation.Scope(mode, value, time.time()+180, threading.Event())
        outcome = await mobile.run(mode, value, scope)
        if outcome != (expected, None):
            actual = outcome[0] if outcome[0] in ("Accept", "Reject", "") else "unexpected"
            print(f"::error::Input {value} expected {expected}, received {actual!r}")
            raise AssertionError("Unexpected decision")
        print(platform, value, expected)

    class StopAfterSession(automation.Scope):
        def check(self):
            super().check()
            self.stop.set()

    try:
        await mobile.run(mode, "1", StopAfterSession(mode, "1", time.time()+180, threading.Event()))
    except PermissionError:
        return
    raise AssertionError("Cancellation ignored")


if __name__ == "__main__":
    if os.environ.get("GITHUB_ACTIONS") != "true":
        sys.exit("Disposable CI only")
    try:
        if sys.argv[1] == "ollama":
            model()
        else:
            asyncio.run(device(sys.argv[1]))
    except httpx.HTTPStatusError as exc:
        print(f"::error::HTTP {exc.response.status_code} at {exc.request.url.path.split('/')[-1]}")
        raise
    except Exception as exc:
        import traceback
        frames = traceback.extract_tb(exc.__traceback__)
        print(f"::error::{type(exc).__name__} " + " ".join(f"{os.path.basename(f.filename)}:{f.lineno}" for f in frames[:7]))
        raise
