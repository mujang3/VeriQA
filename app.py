import proposals
import time
from uuid import UUID
import automation
import json
from phase2 import Bounds, Report, SCHEMA, link_result, snapshot
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def local_only(request: Request, call_next):
    host = request.headers.get("host")
    if host not in {"127.0.0.1:8000", "localhost:8000"}:
        return Response(status_code=403)
    if request.method != "GET" and (
        request.headers.get("origin") != f"http://{host}"
        or request.headers.get("x-veriqa") != "1"
    ):
        return Response(status_code=403)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; object-src 'none'"
    response.headers["Cache-Control"] = "no-store"
    return response


@contextmanager
def database():
    path = Path(os.getenv("VERIQA_DB", Path.home() / ".veriqa" / "local.db"))
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS project(
                    id INTEGER PRIMARY KEY, name TEXT, target TEXT, archived INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS revision(
                    id INTEGER PRIMARY KEY, project INTEGER REFERENCES project,
                    kind TEXT, previous INTEGER UNIQUE REFERENCES revision,
                    req INTEGER REFERENCES revision, data TEXT, approved TEXT,
                    created TEXT DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS result(
                    id INTEGER PRIMARY KEY, item INTEGER REFERENCES revision,
                    status TEXT, actual TEXT, environment TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
            """)
            db.executescript(SCHEMA)
            db.executescript(automation.SCHEMA)
            db.execute("UPDATE automation SET image=NULL WHERE image IS NOT NULL AND expires<=?", (time.time(),))
            db.commit()
            yield db
    finally:
        db.close()


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid", str_max_length=8000)


class Project(Input):
    name: str = Field(min_length=1, max_length=120)
    target: str = ""
    archived: bool = False


class Requirement(Input):
    kind: Literal["R"]
    title: str = Field(min_length=1)
    category: Literal["functional", "quality", "constraint"]
    acceptance: str = Field(min_length=1)
    previous: int | None = None


class Case(Input):
    kind: Literal["C"]
    title: str = Field(min_length=1)
    req: int
    priority: Literal["P1", "P2", "P3"]
    conditions: str = ""
    inputs: str = ""
    steps: str = Field(min_length=1)
    expected: str = Field(min_length=1)
    previous: int | None = None


class Result(Input):
    defect: int | None = None
    status: Literal["PASS", "FAIL", "BLOCKED", "SKIPPED", "ERROR"]
    actual: str = Field(min_length=1)
    environment: str = ""


def writable(db, pid):
    db.execute("BEGIN IMMEDIATE")
    if not db.execute("SELECT 1 FROM project WHERE id=? AND archived=0", (pid,)).fetchone():
        raise HTTPException(409)


def current(db, pid, item, kind):
    row = db.execute("""SELECT * FROM revision WHERE project=? AND id=? AND kind=?
        AND NOT EXISTS (SELECT 1 FROM revision WHERE previous=?)""",
                     (pid, item, kind, item)).fetchone()
    if not row:
        raise HTTPException(409)
    return row


@app.get("/api")
def read():
    with database() as db:
        db.execute("BEGIN")
        return {
            "projects": db.execute("SELECT * FROM project ORDER BY id DESC").fetchall(),
            "items": db.execute("SELECT * FROM revision ORDER BY id DESC").fetchall(),
            "runs": db.execute("""SELECT r.*,o.plan,o.defect,a.mode,a.duration_ms,h.presence,a.image IS NOT NULL AS evidence FROM result r
                LEFT JOIN automation a ON a.result=r.id
                LEFT JOIN header_observation h ON h.result=r.id
                LEFT JOIN observation o ON r.id=o.result ORDER BY r.id DESC""").fetchall(),
            "plans": db.execute("SELECT * FROM plan ORDER BY id DESC").fetchall(),
            "scope": db.execute("SELECT * FROM scope").fetchall(),
            "defects": db.execute("SELECT * FROM defect ORDER BY id DESC").fetchall(),
        }


@app.post("/api/projects")
def project(body: Project, pid: int | None = None):
    with database() as db:
        if pid is None:
            return db.execute("INSERT INTO project(name,target) VALUES(?,?)",
                              (body.name, body.target)).lastrowid
        if not db.execute("UPDATE project SET name=?,target=?,archived=? WHERE id=?",
                          (body.name, body.target, body.archived, pid)).rowcount:
            raise HTTPException(404)
        return pid


@app.post("/api/{pid}/items")
def revision(pid: int, body: Requirement | Case):
    with database() as db:
        writable(db, pid)
        if body.previous is not None:
            current(db, pid, body.previous, body.kind)
        req = body.req if isinstance(body, Case) else None
        if req is not None:
            current(db, pid, req, "R")
        return db.execute("""INSERT INTO revision(project,kind,previous,req,data)
            VALUES(?,?,?,?,?)""", (pid, body.kind, body.previous, req, body.model_dump_json())).lastrowid


@app.post("/api/{pid}/approve/{item}")
def approve(pid: int, item: int):
    with database() as db:
        writable(db, pid)
        case = current(db, pid, item, "C")
        current(db, pid, case["req"], "R")
        db.execute("UPDATE revision SET approved=CURRENT_TIMESTAMP WHERE id=? AND approved IS NULL", (item,))


@app.post("/api/{pid}/run/{item}")
def run(pid: int, item: int, body: Result):
    with database() as db:
        writable(db, pid)
        case = current(db, pid, item, "C")
        current(db, pid, case["req"], "R")
        if not case["approved"]:
            raise HTTPException(409)
        result = db.execute("INSERT INTO result(item,status,actual,environment) VALUES(?,?,?,?)",
                          (item, body.status, body.actual, body.environment)).lastrowid
        link_result(db, pid, item, result, body.defect)
        return result


@app.post("/api/{pid}/generate/{req}")
def generate(pid: int, req: int, body: Bounds):
    with database() as db:
        writable(db, pid)
        title = Requirement.model_validate_json(current(db, pid, req, "R")["data"]).title
        created = []
        for draft in body.drafts(req, title):
            payload = json.dumps(draft, ensure_ascii=False)
            if not db.execute("SELECT 1 FROM revision WHERE req=? AND data=?", (req, payload)).fetchone():
                created.append(db.execute("""INSERT INTO revision(project,kind,req,data)
                    VALUES(?,'C',?,?)""", (pid, req, payload)).lastrowid)
        return created


@app.post("/api/{pid}/plans")
def freeze(pid: int):
    with database() as db:
        writable(db, pid)
        return snapshot(db, pid)


@app.post("/api/{pid}/failures/{failure}")
def report(pid: int, failure: int, body: Report):
    with database() as db:
        writable(db, pid)
        inserted = db.execute("""INSERT OR IGNORE INTO defect(failure,severity,reproduction,evidence)
            SELECT r.id,?,?,? FROM result r JOIN revision i ON r.item=i.id
            WHERE r.id=? AND i.project=? AND r.status='FAIL'
            AND NOT EXISTS (SELECT 1 FROM automation a WHERE a.result=r.id AND a.mode LIKE '%-mock')""",
                              (body.severity, body.reproduction, body.evidence, failure, pid))
        if not inserted.rowcount:
            raise HTTPException(409)
        return inserted.lastrowid


@app.post("/api/{pid}/close/{defect}")
def close(pid: int, defect: int):
    with database() as db:
        writable(db, pid)
        if not db.execute("""UPDATE defect SET closed=CURRENT_TIMESTAMP WHERE id=? AND closed IS NULL
            AND (SELECT r.status FROM observation o JOIN result r ON r.id=o.result
                 JOIN revision i ON r.item=i.id WHERE o.defect=? AND i.project=?
                 ORDER BY r.id DESC LIMIT 1)='PASS'""", (defect, defect, pid)).rowcount:
            raise HTTPException(409)


def validate_run(db, pid, item):
    writable(db, pid)
    case = current(db, pid, item, "C")
    current(db, pid, case["req"], "R")
    if not case["approved"]:
        raise HTTPException(409)
    target = db.execute("SELECT target FROM project WHERE id=?", (pid,)).fetchone()[0]
    return target, json.loads(case["data"])


@app.post("/api/{pid}/automatic/{item}")
def automatic(pid: int, item: int, grant: automation.Grant):
    with database() as db:
        target, data = validate_run(db, pid, item)
        value, expected = automation.authorize(grant, target, data)
        if not db.execute("INSERT OR IGNORE INTO grant_log VALUES(?,?,?,?,?)",
                          (str(grant.token), item, grant.mode, grant.expires, grant.capture)).rowcount:
            raise HTTPException(409)
        plan = db.execute("SELECT max(id) FROM plan WHERE project=?", (pid,)).fetchone()[0]
    start = time.monotonic()
    status, actual, image, presence = automation.launch(pid, grant, value, expected)
    duration = round(1000 * (time.monotonic() - start))
    with database() as db:
        if validate_run(db, pid, item)[0] != target:
            raise HTTPException(409)
        if plan != db.execute("SELECT max(id) FROM plan WHERE project=?", (pid,)).fetchone()[0]:
            raise HTTPException(409)
        result = db.execute("INSERT INTO result(item,status,actual,environment) VALUES(?,?,?,?)",
                            (item, status, actual, target)).lastrowid
        if not grant.mode.endswith("-mock"):
            link_result(db, pid, item, result, None)
        if presence is not None:
            db.execute("INSERT INTO header_observation VALUES(?,?)", (result, json.dumps(presence)))
        db.execute("INSERT INTO automation VALUES(?,?,?,?,?,?)",
                   (result, str(grant.token), grant.mode, duration, image, int(time.time()) + 604800))
        return result


@app.post("/api/{pid}/stop/{token}")
def stop(pid: int, token: UUID):
    automation.cancel(pid, token)


@app.get("/api/evidence/{result}")
def evidence(result: int):
    with database() as db:
        row = db.execute("SELECT image FROM automation WHERE result=?", (result,)).fetchone()
        if not row or not row[0]:
            raise HTTPException(404)
        return Response(row[0], media_type="image/png")


def proposal_source(db, pid, req):
    writable(db, pid)
    return json.loads(current(db, pid, req, "R")["data"])


@app.post("/api/{pid}/preview/{req}")
def preview(pid: int, req: int, options: proposals.Preview):
    with database() as db:
        return proposals.issue(pid, req, proposal_source(db, pid, req), options)


@app.post("/api/{pid}/propose/{req}")
async def propose(pid: int, req: int, grant: proposals.Consent):
    with database() as db:
        request = proposals.consume(pid, req, proposal_source(db, pid, req), grant)
    cases = await proposals.propose(req, request)
    with database() as db:
        proposal_source(db, pid, req)
        ids = []
        for case in cases:
            data = dict(kind="C", req=req, priority="P2", **case.model_dump())
            data["rationale"] = request["provider"] + " · " + data["rationale"]
            ids.append(db.execute("""INSERT INTO revision(project,kind,req,data)
                VALUES(?,'C',?,?)""", (pid, req, json.dumps(data, ensure_ascii=False))).lastrowid)
        return ids


@app.post("/api/sample/{lang}")
def create_sample(lang: Literal["ko", "en"]):
    """Create a local practice project without approval, runs or external calls."""
    ko = lang == "ko"
    name = "예약 서비스 · 실습" if ko else "Reservation practice"
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        pid = db.execute("INSERT INTO project(name,target) VALUES(?,?)",
                         (name, automation.TARGET)).lastrowid
        requirement = Requirement(kind="R", title="예약 인원" if ko else "Guests",
                                  category="functional",
                                  acceptance="1~6명만 허용" if ko else "Accept 1 to 6 guests")
        req = db.execute("INSERT INTO revision(project,kind,data) VALUES(?,'R',?)",
                         (pid, requirement.model_dump_json())).lastrowid
        for draft in Bounds(low=1, high=6, lang=lang).drafts(req, requirement.title):
            db.execute("INSERT INTO revision(project,kind,req,data) VALUES(?,'C',?,?)",
                       (pid, req, json.dumps(draft, ensure_ascii=False)))
        return pid


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent / "dist", html=True, check_dir=False))
