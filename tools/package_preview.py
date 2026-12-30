"""Package only reviewed runtime files and assets referenced by Vite."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts/VeriQA-preview.zip"
FILES = ("LICENSE", "app.py", "automation.py", "mobile.py", "phase2.py", "proposals.py",
         "veriqa.py", "requirements.txt", "dist/index.html", "README.md", "AGENTS.md",
         "ROADMAP.md", "SECURITY.md", "docs/screens/intro.jpg", "docs/screens/welcome.jpg",
         "docs/screens/overview.jpg", "docs/screens/cases.jpg", "docs/screens/review.jpg")


def build():
    index = (ROOT / "dist/index.html").read_text(encoding="utf-8")
    assets = re.findall(r'"/(assets/[\w.-]+\.(?:css|js))"', index)
    if {Path(path).suffix for path in assets} != {".js", ".css"}:
        raise ValueError("Unexpected Vite output")
    files = [ROOT / path for path in FILES]
    files.extend(ROOT / "dist" / asset for asset in assets)
    docs = subprocess.check_output(["git", "ls-files", "-z", "docs/*.md"], cwd=ROOT)
    files.extend(ROOT / name for name in docs.decode().split("\0") if name)
    OUT.parent.mkdir(exist_ok=True)
    with ZipFile(OUT, "w", ZIP_DEFLATED) as archive:
        for file in files:
            if file.is_symlink() or not file.resolve().is_relative_to(ROOT):
                raise ValueError("Unsafe file")
            archive.write(file, "VeriQA/" + file.relative_to(ROOT).as_posix())
        for dep in ("react", "react-dom", "scheduler", "lucide-react"):
            archive.write(ROOT / "node_modules" / dep / "LICENSE", f"VeriQA/notices/{dep}.txt")
    digest = sha256(OUT.read_bytes()).hexdigest()
    OUT.with_suffix(".zip.sha256").write_text(f"{digest}  {OUT.name}\n", encoding="ascii")
    print(OUT.name, OUT.stat().st_size, digest)


if __name__ == "__main__":
    build()
