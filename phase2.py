from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA = """
CREATE TABLE IF NOT EXISTS plan(
    id INTEGER PRIMARY KEY, project INTEGER REFERENCES project, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS scope(
    plan INTEGER REFERENCES plan, item INTEGER REFERENCES revision, PRIMARY KEY(plan,item));
CREATE TABLE IF NOT EXISTS defect(
    id INTEGER PRIMARY KEY, failure INTEGER UNIQUE REFERENCES result, severity TEXT,
    reproduction TEXT, evidence TEXT, closed TEXT);
CREATE TABLE IF NOT EXISTS observation(
    result INTEGER PRIMARY KEY REFERENCES result, plan INTEGER REFERENCES plan, defect INTEGER REFERENCES defect);
"""


class Bounds(BaseModel):
    model_config = ConfigDict(extra="forbid")
    low: int = Field(strict=True, ge=-9007199254740990, le=9007199254740990)
    high: int = Field(strict=True, ge=-9007199254740990, le=9007199254740990)
    lang: Literal["ko", "en"] = "ko"

    @model_validator(mode="after")
    def ordered(self):
        if self.low > self.high:
            raise ValueError("Invalid range")
        return self

    def drafts(self, req, title):
        lo, hi = self.low, self.high
        en = self.lang == "en"
        points = {}
        for edge, name in [(lo, "min"), (hi, "max")]:
            for offset in (-1, 0, 1):
                points.setdefault(edge + offset, []).append(f"{name}{offset:+}")
        for value, reasons in sorted(points.items()):
            valid = lo <= value <= hi
            partition = "valid" if valid else ("below" if value < lo else "above")
            yield dict(kind="C", req=req, title=f"{title[:7900]} · {value}", priority="P2",
                       inputs=str(value), steps=f"Submit {value}" if en else f"{value} 입력 후 제출",
                       expected=(("Accept" if valid else "Reject") if en else ("허용" if valid else "거절")),
                       rationale=f"BVA [{lo}, {hi}] · {', '.join(reasons)} · EP {partition}")


class Report(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    severity: Literal["S1", "S2", "S3", "S4"]
    reproduction: str = Field(min_length=1, max_length=8000)
    evidence: str = Field(max_length=8000, default="")


def snapshot(db, pid):
    plan = db.execute("INSERT INTO plan(project) VALUES(?)", (pid,)).lastrowid
    db.execute("""INSERT INTO scope
        SELECT ?, r.id FROM revision r WHERE r.project=?
        AND NOT EXISTS (SELECT 1 FROM revision WHERE previous=r.id)
        AND (r.kind='R' OR (r.approved IS NOT NULL AND
            NOT EXISTS (SELECT 1 FROM revision WHERE previous=r.req)))""", (plan, pid))
    if not db.execute("""SELECT 1 FROM scope s JOIN revision r ON s.item=r.id
                         WHERE s.plan=? AND r.kind='C'""", (plan,)).fetchone():
        raise HTTPException(409)
    return plan


def link_result(db, pid, item, result, defect):
    plan = db.execute("SELECT max(id) FROM plan WHERE project=?", (pid,)).fetchone()[0]
    if defect is not None:
        source = db.execute("""SELECT o.plan FROM defect d JOIN result r ON d.failure=r.id
            LEFT JOIN observation o ON o.result=r.id
            WHERE d.id=? AND d.closed IS NULL AND r.item=?""", (defect, item)).fetchone()
        if not source:
            raise HTTPException(409)
        plan = source["plan"]
    elif not db.execute("SELECT 1 FROM scope WHERE plan=? AND item=?", (plan, item)).fetchone():
        plan = None
    db.execute("INSERT INTO observation VALUES(?,?,?)", (result, plan, defect))
