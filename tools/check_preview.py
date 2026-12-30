"""Integration check for a fresh unpacked candidate, separate from the source checkout."""
from contextlib import contextmanager, closing
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import Request, urlopen
from zipfile import ZipFile

from package_preview import OUT

URL = "http://127.0.0.1:8000"


def get(path, body=None):
    request = Request(URL + path, data=json.dumps(body).encode() if body is not None else None,
                      headers={"Origin": URL, "X-VeriQA": "1", "Content-Type": "application/json"})
    with urlopen(request, timeout=5) as response:
        return response.read()


@contextmanager
def server(folder, env):
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", 8000)) == 0:
            raise RuntimeError("Stop the existing server before testing")
    python = folder / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
    process = subprocess.Popen([python if os.name == "nt" else sys.executable, folder / "veriqa.py", "start"], cwd=folder.parent, env=env)
    try:
        for _ in range(200):
            if process.poll() is not None:
                raise RuntimeError("Preview exited")
            try:
                get("/")
                break
            except OSError:
                time.sleep(.1)
        else:
            raise RuntimeError("Preview did not start")
        yield
    finally:
        process.terminate()
        process.wait(timeout=15)


class Preview(unittest.TestCase):
    def test_preview(self):
        self.assertEqual(sha256(OUT.read_bytes()).hexdigest(),
                         OUT.with_suffix(".zip.sha256").read_text().split()[0])
        with tempfile.TemporaryDirectory() as directory, ZipFile(OUT) as archive:
            root = Path(directory) / "시험 공간"
            self.assertIsNone(archive.testzip())
            self.assertIn("VeriQA/docs/USER_GUIDE.md", archive.namelist())
            readme = archive.read("VeriQA/README.md").decode("utf-8")
            screens = re.findall(r"\]\((docs/screens/[a-z]+\.jpg)\)", readme)
            self.assertEqual(set(screens), {f"docs/screens/{name}.jpg" for name in
                                            ("intro", "welcome", "overview", "cases", "review")})
            for screen in screens:
                self.assertIn("VeriQA/" + screen, archive.namelist())
            self.assertEqual(len([n for n in archive.namelist() if n.startswith("VeriQA/notices/")]), 4)
            self.assertFalse(any(name.endswith((".db", ".env", ".sqlite", ".png", ".pyc"))
                                 for name in archive.namelist()))
            archive.extractall(root)
            folder = root / "VeriQA"
            db = root / "fresh.db"
            env = dict(os.environ, VERIQA_DB=str(db))
            env.pop("PYTHONPATH", None)

            def command(*args, success=True):
                completed = subprocess.run([sys.executable, folder / "veriqa.py", *args],
                                           cwd=root, env=env)
                self.assertEqual(completed.returncode == 0, success)

            command("install")
            with server(folder, env):
                html = get("/").decode()
                self.assertIn("VeriQA", html)
                assets = re.findall(r'["\x27](/assets/[^"\x27]+)', html)
                self.assertGreaterEqual(len(assets), 2)
                for path in assets:
                    self.assertGreater(len(get(path)), 100)
                self.assertEqual(json.loads(get("/api"))["projects"], [])
                get("/api/projects", {"name": "신규"})
            self.assertTrue(db.is_file())

            # Phase 1 database, before plan, automation and observation tables existed.
            legacy = root / "legacy.db"
            with closing(sqlite3.connect(legacy)) as conn:
                conn.executescript("""
                CREATE TABLE project(id INTEGER PRIMARY KEY,name TEXT,target TEXT,archived INTEGER DEFAULT 0);
                CREATE TABLE revision(id INTEGER PRIMARY KEY, project INTEGER REFERENCES project,kind TEXT,
                  previous INTEGER UNIQUE REFERENCES revision,req INTEGER REFERENCES revision,
                  data TEXT,approved TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE result(id INTEGER PRIMARY KEY,item INTEGER REFERENCES revision,status TEXT,
                  actual TEXT,environment TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
                INSERT INTO project(name,target) VALUES('예약','demo://reservation');
                INSERT INTO revision(project,kind,data) VALUES(1,'R','{"kind":"R","title":"인원","category":"functional","acceptance":"1~6"}');
                INSERT INTO revision(project,kind,req,data,approved) VALUES(1,'C',1,
                  '{"kind":"C","title":"7명","req":1,"steps":"입력","inputs":"7","expected":"거절","priority":"P2"}',CURRENT_TIMESTAMP);
                INSERT INTO result(item,status,actual,environment) VALUES(2,'FAIL','예약됨','test');
                """)
            env["VERIQA_DB"] = str(legacy)
            before = root / "before.db"
            command("backup", before)
            with server(folder, env):
                upgraded = json.loads(get("/api"))
                self.assertEqual(upgraded["runs"][0]["actual"], "예약됨")
                self.assertEqual(json.loads(get("/api/1/plans", {})), 1)
                self.assertEqual(len(json.loads(get("/api"))["scope"]), 2)
            after = root / "after.db"
            command("backup", after)
            command("backup", before, success=False)
            command("restore", before, success=False)
            env["VERIQA_DB"] = str(root / "restored.db")
            command("restore", folder / "README.md", success=False)
            command("restore", after)
            with server(folder, env):
                recovered = json.loads(get("/api"))
                self.assertEqual(recovered["runs"], upgraded["runs"])
                self.assertEqual(len(recovered["plans"]), 1)
            env["VERIQA_DB"] = str(root / "rollback.db")
            command("restore", before)
            with closing(sqlite3.connect(env["VERIQA_DB"])) as conn:
                self.assertIsNone(conn.execute("SELECT name FROM sqlite_master WHERE name='plan'").fetchone())
                self.assertEqual(conn.execute("SELECT actual FROM result").fetchone()[0], "예약됨")


if __name__ == "__main__":
    unittest.main()
