"""A small server for the page, and the browser that opens it. Throwaway."""
import json, mimetypes, os, subprocess, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STATIC = Path("ui/static")
sent = []
answer, ROUTES = None, frozenset()

def until(what, true, seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if got := true(): return got
        time.sleep(0.1)
    raise SystemExit(f"FAILED: {what}")
def ok(what, true=True):
    if not true: raise SystemExit(f"FAILED: {what}")
    print("ok:", what, flush=True)

class H(BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def say(self, status, body, kind="application/json"):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status); self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ROUTES: return self.say(*answer("GET", path, None))
        if path == "/":
            page = (STATIC / "index.html").read_text("utf-8")
            for gone in ("app.js", "reload.js", "phone.js"):
                page = page.replace(f'<script src="/static/{gone}" defer></script>', "")
            return self.say(200, page.encode(), "text/html; charset=utf-8")
        file = STATIC / path.rpartition("/")[2]
        if path.startswith("/static/") and file.is_file():
            return self.say(200, file.read_bytes(), mimetypes.guess_type(file.name)[0] or "text/plain")
        self.say(404, {"error": "not here"})
    def do_POST(self):
        sent.append(self.path)
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        if self.path in ROUTES: return self.say(*answer("POST", self.path, body))
        self.say(404, {"error": "not here"})

server = ThreadingHTTPServer(("127.0.0.1", 0), H); server.daemon_threads = True
threading.Thread(target=server.serve_forever, daemon=True).start()
port = 9515
WINDOWS = os.name == "nt"
program = [str(Path(os.environ["EDGEWEBDRIVER"]) / "msedgedriver.exe"), f"--port={port}"] if WINDOWS else ["safaridriver", "-p", str(port)]
driver = subprocess.Popen(program, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def wd(method, path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.load(r)["value"]
    except urllib.error.HTTPError as e: raise SystemExit(f"FAILED: {method} {path}: {e.read()[:1500]}")
def up():
    try: return wd("GET", "/status")["ready"]
    except OSError: return False
until("the driver", up)
wanted = {"browserName": "MicrosoftEdge", "ms:edgeOptions": {"args": ["--no-first-run", "--window-size=1200,900"]}} if WINDOWS else {"browserName": "safari"}
def begin():
    """Safari may need a while at its first start; Chrome stands in when it does not come at all."""
    global driver, wanted
    for turn in range(3):
        try: return wd("POST", "/session", {"capabilities": {"alwaysMatch": wanted}})["sessionId"]
        except (SystemExit, OSError) as error:
            print("no session:", str(error)[:160], flush=True)
            if WINDOWS or turn == 2: raise
            driver.kill(); time.sleep(2)
            line = ["safaridriver", "-p", str(port)]
            if turn == 1:
                line = [str(Path(os.environ["CHROMEWEBDRIVER"]) / "chromedriver"), f"--port={port}"]
                wanted = {"browserName": "chrome", "goog:chromeOptions": {"args": ["--no-first-run", "--window-size=1200,900"]}}
            driver = subprocess.Popen(line, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            until("the driver", up)
session = begin()
S = f"/session/{session}"
js = lambda code, *a: wd("POST", S + "/execute/sync", {"script": code, "args": list(a)})
def find(css): return next(iter(wd("POST", S + "/element", {"using": "css selector", "value": css}).values()))
click = lambda css: wd("POST", f"{S}/element/{find(css)}/click", {})
keys = lambda css, t: wd("POST", f"{S}/element/{find(css)}/value", {"text": t})
said = lambda: js("return document.getElementById('models-said').textContent")
files = lambda: js("return document.getElementById('model-files').textContent")
opened = lambda: js("return [...document.querySelectorAll('#model-folders .any-wrap')].map((n) => n.textContent)")
off = lambda: js("return document.querySelector('#model-files-page form button').disabled")
BUTTON = "#model-files-page form button"
hint = lambda: js("return document.getElementById('model-folder').placeholder")
html = lambda: js("return document.getElementById('model-files-page').outerHTML")
def show():
    wd("POST", S + "/url", {"url": f"http://127.0.0.1:{server.server_port}/"})
    until("the page's scripts", lambda: js("return document.readyState === 'complete' && typeof showModelFiles") == "function")
    js("for (let n = document.getElementById('panel'); n; n = n.parentElement) { n.hidden = false; n.removeAttribute('inert'); } showModelFiles();")
    until("the page", lambda: "\u2026" != files())
def end():
    try: wd("DELETE", S)
    except BaseException: pass
    driver.kill()
