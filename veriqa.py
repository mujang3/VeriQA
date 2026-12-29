"""VeriQA portable launcher. All setup and recovery commands use the standard library."""
import argparse
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import venv
from contextlib import closing

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
DB = Path(os.getenv("VERIQA_DB", Path.home() / ".veriqa" / "local.db"))


def check(db):
    db.execute("PRAGMA trusted_schema=OFF")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite integrity check failed")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Broken references")
    for query in ("SELECT id,name,target,archived FROM project",
                  "SELECT id,project,kind,previous,req,data,approved,created FROM revision",
                  "SELECT id,item,status,actual,environment,created FROM result"):
        db.execute(query + " LIMIT 0")


def copy_database(source, destination):
    if not source.is_file():
        raise ValueError("Missing database")
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as original:
        check(original)
        destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if any(Path(str(destination) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
            raise ValueError("Choose a fresh destination without SQLite sidecars")
        os.close(os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        try:
            with closing(sqlite3.connect(destination)) as output:
                original.backup(output)
                check(output)
        except BaseException:
            destination.unlink()
            raise


def main():
    parser = argparse.ArgumentParser(description="VeriQA local preview")
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("install", "start", "chromium"):
        commands.add_parser(action)
    for action in ("backup", "restore"):
        commands.add_parser(action).add_argument("file", type=Path)
    args = parser.parse_args()
    if args.action == "backup":
        copy_database(DB, args.file)
    elif args.action == "restore":
        copy_database(args.file, DB)
    elif args.action == "install":
        if sys.version_info[:2] != (3, 12):
            parser.error("Use Python 3.12")
        if not (ROOT / "dist/index.html").is_file():
            parser.error("Build the frontend first or use the preview ZIP")
        if not PYTHON.exists():
            venv.EnvBuilder(with_pip=True).create(ENV)
        subprocess.run([PYTHON, "-m", "pip", "install", "-r", ROOT / "requirements.txt"], check=True)
        subprocess.run([PYTHON, "-m", "pip", "check"], check=True)
    elif not PYTHON.is_file():
        parser.error("Run python veriqa.py install first")
    elif args.action == "chromium":
        subprocess.run([PYTHON, "-m", "playwright", "install", "chromium"], check=True)
    else:
        if Path(sys.prefix).resolve() != ENV.resolve():
            command = [str(PYTHON), str(ROOT / "veriqa.py"), "start"]
            if os.name == "nt":
                sys.exit(subprocess.call(command))
            os.execv(str(PYTHON), command)
        import uvicorn
        uvicorn.run("app:app", host="127.0.0.1", port=8000, workers=1, access_log=False)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sqlite3.Error, subprocess.CalledProcessError) as error:
        sys.exit(f"VeriQA: {error}")
