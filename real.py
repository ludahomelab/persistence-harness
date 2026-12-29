"""The page of the branch in Edge, the program's own answers, and Windows' real dialog, worked by hand messages.
Run in the checkout of the branch. The run's own page around it is left out (app.js)."""
import ctypes, json, mimetypes, os, subprocess, sys, tempfile, threading, time, urllib.request
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, os.getcwd())
from app import models

STATIC = Path("ui/static")
u = ctypes.WinDLL("user32", use_last_error=True)
u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p]
u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p]
FN = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

def text(w):
    b = ctypes.create_unicode_buffer(512); u.GetWindowTextW(w, b, 512); return b.value
def cls(w):
    b = ctypes.create_unicode_buffer(256); u.GetClassNameW(w, b, 256); return b.value
def windows(of=None):
    got = []
    cb = FN(lambda w, _: got.append(w) or True)
    u.EnumChildWindows(of, cb, 0) if of else u.EnumWindows(cb, 0)
    return got
def dialogs():
    return [w for w in windows() if text(w) == models.CHOOSE and cls(w) == "#32770" and u.IsWindowVisible(w)]
def until(what, true, seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if got := true(): return got
        time.sleep(0.1)
    raise SystemExit(f"FAILED: {what}")
def ok(what, true=True):
    if not true: raise SystemExit(f"FAILED: {what}")
    print("ok:", what, flush=True)

data, mine = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp()).resolve() / "Modèles 模型"
import struct
t = lambda x: struct.pack("<Q", len(x)) + x
GGUF = b"GGUF" + struct.pack("<IQQ", 3, 0, 1) + t(b"general.architecture") + struct.pack("<I", 8) + t(b"llama") + bytes(64)
mine.mkdir(); (mine / "my-own-model.gguf").write_bytes(GGUF)
typed = mine.with_name("typed"); typed.mkdir(); (typed / "another.gguf").write_bytes(GGUF)
of = models.Models(data)
asker = [None]

class H(BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def say(self, status, body, kind="application/json"):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status); self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        path = self.path.split("?")[0]
        if path in models.ROUTES: return self.say(*of.answer("GET", path, None, asker[0]))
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
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        if self.path in models.ROUTES: return self.say(*of.answer("POST", self.path, body, asker[0]))
        self.say(404, {"error": "not here"})

server = ThreadingHTTPServer(("127.0.0.1", 0), H); server.daemon_threads = True
threading.Thread(target=server.serve_forever, daemon=True).start()
port = 9515
driver = subprocess.Popen([str(Path(os.environ["EDGEWEBDRIVER"]) / "msedgedriver.exe"), f"--port={port}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def wd(method, path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.load(r)["value"]
    except urllib.error.HTTPError as e: raise SystemExit(f"FAILED: {method} {path}: {e.read()[:1500]}")
import urllib.error
def up():
    try: return wd("GET", "/status")["ready"]
    except OSError: return False
until("the driver", up)
session = wd("POST", "/session", {"capabilities": {"alwaysMatch": {"browserName": "MicrosoftEdge", "ms:edgeOptions": {"args": ["--no-first-run", "--window-size=1200,900"]}}}})["sessionId"]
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
try:
    wd("POST", S + "/url", {"url": f"http://127.0.0.1:{server.server_port}/"})
    until("the page's scripts", lambda: js("return typeof showModelFiles") == "function")
    js("for (let n = document.getElementById('panel'); n; n = n.parentElement) { n.hidden = false; n.removeAttribute('inert'); } showModelFiles();")
    until("the page", lambda: "No model file" in files())
    print("Edge", wd("GET", S)["browserVersion"] if False else js("return navigator.userAgent.split(' ').pop()"), "| Windows", sys.getwindowsversion()[:3])
    ok("the box says it may stay empty", js("return document.getElementById('model-folder').placeholder") == "Folder path, or leave empty to choose")

    click(BUTTON); w = until("the dialog", dialogs)[0]
    ok("an empty box and a click open Windows' dialog")
    ok("the page says so, and the button waits", said().startswith("Choose the folder in the window") and off())
    ok("only one dialog, also when another page asks", of.answer("POST", "/api/models/choose", {})[1] == {"error": models.CHOOSING} and len(dialogs()) == 1)
    top = u.GetWindowLongW(u.GetWindow(w, 4), -20) & 8
    ok("its owner stands above other windows", bool(top))
    u.PostMessageW(w, 0x111, 2, 0)
    until("cancelled", lambda: not dialogs() and not off())
    ok("cancel changes nothing", said() == "" and opened() == [])

    click(BUTTON); w = until("the dialog again", dialogs)[0]; time.sleep(1)
    edit = until("its box", lambda: [c for c in windows(w) if cls(c) == "Edit" and u.IsWindowVisible(c)])[-1]
    buf = ctypes.create_unicode_buffer(str(mine))
    u.SendMessageW(edit, 0x0C, None, ctypes.cast(buf, ctypes.c_void_p))
    ok_button = u.GetDlgItem(w, 1); u.PostMessageW(ok_button, 0xF5, None, None)
    until("the chosen folder in the page", lambda: opened())
    ok("the chosen folder is opened, with its name as it is", opened() == [str(mine)])
    until("its model", lambda: str(mine) in files()); print("listed:", ascii(files()))
    ok("the model file in it is shown, and the box is empty", js("return document.getElementById('model-folder').value") == "" and not off())

    keys("#model-folder", str(typed)); click(BUTTON)
    until("the typed folder", lambda: str(typed) in opened())
    until("its model too", lambda: str(typed) in files())
    ok("a typed folder opens as before, without a dialog", not dialogs())

    asker[0] = object(); click(BUTTON)
    until("the refusal", lambda: said() == models.AT_THE_PC)
    ok("another device gets the reason and no dialog", not dialogs() and not off())
    asker[0] = None

    click(BUTTON); until("the dialog once more", dialogs); of.stop()
    until("it ends with the program", lambda: not dialogs())
    ok("an open dialog ends with the program")
    print("ALL OK")
finally:
    try: wd("DELETE", S)
    except BaseException: pass
    driver.kill()
