"""Q11: exercise the built React app in a disposable mobile browser."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

if os.environ.get("GITHUB_ACTIONS") != "true":
    sys.exit("Disposable CI only")

with tempfile.TemporaryDirectory() as scratch:
    root = Path(scratch)
    for source in Path.cwd().glob("*.py"):
        shutil.copy(source, root)
    shutil.copytree("dist", root / "dist")
    index = root / "dist/index.html"
    index.write_text(index.read_text().replace("</body>", '<script src="/probe.js" defer></script></body>'))
    shutil.copy("tools/live-ui.js", root / "dist/probe.js")
    log = root / "server.log"
    with log.open("w") as output:
        proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app"], cwd=root,
                                env={**os.environ, "VERIQA_DB": str(root / "ui.db")},
                                stdout=output, stderr=subprocess.STDOUT)
        try:
            def wait_for(marker, seconds):
                end = time.monotonic() + seconds
                while time.monotonic() < end and proc.poll() is None:
                    if marker in log.read_text():
                        return
                    time.sleep(.5)
                print(log.read_text()[-1500:])
                raise RuntimeError(marker)

            wait_for("Uvicorn running", 30)
            url = "http://127.0.0.1:8000/"
            if sys.argv[1] == "ios":
                subprocess.run(["xcrun", "simctl", "openurl", os.environ["VERIQA_IOS_UDID"], url], check=True)
            elif sys.argv[1] == "android":
                adb = ["adb", "-s", "emulator-5554"]
                subprocess.run(adb + ["reverse", "tcp:8000", "tcp:8000"], check=True)
                try:
                    subprocess.run(adb + ["shell", "am", "start", "-a", "android.intent.action.VIEW",
                                          "-d", url, "com.android.chrome"], check=True)
                    wait_for("GET /probe.js?passed HTTP", 90)
                finally:
                    subprocess.run(adb + ["reverse", "--remove", "tcp:8000"], check=True)
            elif sys.argv[1] == "chromium":
                from playwright.sync_api import sync_playwright
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
                    browser.new_page(viewport={"width": 360, "height": 780}, is_mobile=True).goto(url)
                    wait_for("GET /probe.js?passed HTTP", 15)
                    browser.close()
            else:
                raise ValueError("Unsupported target")
            if sys.argv[1] == "ios":
                wait_for("GET /probe.js?passed HTTP", 90)
        finally:
            proc.terminate()
            proc.wait(timeout=15)
