"""Run the bundled reservation page in Simulator Safari, independently of Appium."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mobile import PAGE

if os.environ.get("GITHUB_ACTIONS") != "true":
    sys.exit("Disposable CI only")

token = "/" + secrets.token_hex(20)
page = PAGE + """
<script>
const results = [];
for (const value of ['6', '7']) {
  document.querySelector('#guests').value = value;
  document.querySelector('#check').click();
  results.push(document.querySelector('#decision').textContent);
}
location.replace(location.pathname + '/' + results.join('-'));
</script>"""


class Probe(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == token:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(page.encode())
        elif self.path == token + "/Accept-Reject" and "Mobile/" in self.headers.get("User-Agent", ""):
            self.server.passed = True
            self.send_response(204)
            self.end_headers()
        else:
            self.send_error(404)


with HTTPServer(("127.0.0.1", 0), Probe) as server:
    server.timeout = 1
    server.passed = False
    subprocess.run(["xcrun", "simctl", "openurl", os.environ["VERIQA_IOS_UDID"],
                    f"http://127.0.0.1:{server.server_port}{token}"], check=True, timeout=60)
    deadline = time.monotonic() + 90
    while not server.passed and time.monotonic() < deadline:
        server.handle_request()
    if not server.passed:
        sys.exit("Safari did not report Accept and Reject")
    print("Simulator Safari verified both decisions")
