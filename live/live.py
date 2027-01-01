"""The real program on this machine, asked as its own page asks: setup with a computer for the AI, a second one, a run
with two models that write to each other, a Link through the real relay to another harness, and the stops."""
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "from-source"), str(ROOT / "relay")]
import harness_window as hw  # noqa: E402
import night  # noqa: E402

DATA = hw.data_folder()
BIG, OUT = Path(r"D:\live"), ROOT / "out"
PORT, RELAY_PORT, KEY = 8099, 8787, "made-up-access-key-of-this-test"
results = []
t0 = time.monotonic()


def say(*words):
    print(f"[{time.monotonic() - t0:7.1f}]", *words, flush=True)


def check(what, good, more=""):
    results.append((what, bool(good)))
    say("OK  " if good else "BAD ", what, more if not good else "")


def until(what, look, seconds, every=2.0, quiet=False):
    end, last = time.monotonic() + seconds, None
    while time.monotonic() < end:
        try:
            if found := look():
                return found
        except (OSError, ValueError, KeyError, night.Refused, sqlite3.Error, night.HTTPException) as error:
            last = f"{type(error).__name__}: {error}"
        time.sleep(every)
    raise TimeoutError(f"{what} did not come within {seconds} s ({last})")


class Page(night.Program):
    """The page of the program, for the open run and the other one of its pair."""

    def get(self, path, **query):
        from urllib.parse import urlencode
        return self._page("GET", f"{path}?{urlencode(query)}".rstrip("?"))[1]

    def post(self, path, body=None):
        return self._page("POST", path, body or {})[1]


page = Page(DATA)


# ---- setup

def setup():
    hw.ensure_host(DATA)
    state = until("setup's page", lambda: page.get("/api/setup"), 60)
    say("PC:", json.dumps(state["pc"])[:600])
    say("problems:", [s["problems"] for s in state["steps"]])
    page.post("/api/setup/step", {"step": "places", "values": {"folder": str(BIG)}})
    values = {"url": f"http://127.0.0.1:{PORT}/v1", "model": "puppet", "context": 65536, "vision": False}
    page.post("/api/setup/step", {"step": "engine", "values": values})
    page.post("/api/setup/test", {"url": values["url"], "model": "puppet"})
    test = until("the test of the server", lambda: (s := step("engine"))["test"]["state"] not in ("working",) and s["test"], 300)
    say("server test:", json.dumps(test)[:900])
    page.post("/api/setup/step", {"step": "machine", "values": {"wanted": True, "firewall": True}})
    state = page.get("/api/setup")
    say("review:", json.dumps(state["review"])[:1500])
    page.post("/api/setup/install", {"agreed": True, "key": state["review"]["key"]})
    shown = ""
    end = time.monotonic() + 5400
    while time.monotonic() < end:
        state = page.get("/api/setup")
        work = state["work"]
        now = json.dumps([work["state"], (work["now"] or {}).get("task"), (work["now"] or {}).get("text")])
        if now != shown:
            shown = now
            say("setup:", now[:300])
        if work["wait"]:
            say("asks:", json.dumps(work["wait"])[:600])
            page.post("/api/setup/admin", {"key": work["wait"]["key"], "approve": True})
        if work["state"] in ("done", "failed", "stopped"):
            break
        time.sleep(3)
    say("setup ended:", json.dumps(work)[:3000])
    check("setup builds the AI's computer", work["state"] == "done")
    if work["state"] != "done":
        raise SystemExit("setup did not end well")
    page.post("/api/setup/begin", {})
    until("the first run's page", lambda: page.get("/api/life").get("app"), 300)


def step(name):
    return next(s for s in page.get("/api/setup")["steps"] if s["id"] == name)


def second_computer():
    now = page.get("/api/runs/second")
    say("second:", json.dumps(now)[:900])
    if now["state"] == "none":
        page.post("/api/runs/second", {"agreed": [p["id"] for p in now["needs"]["parts"]]})
    shown, end = "", time.monotonic() + 5400
    while time.monotonic() < end:
        now = page.get("/api/runs/second")
        if (line := json.dumps([now["state"], now.get("text")])) != shown:
            shown = line
            say("second:", line[:300])
        if now.get("wait"):
            page.post("/api/runs/second", {"key": now["wait"]["key"], "yes": True})
        if now["state"] in ("ready", "failed", "cannot", "stopped"):
            break
        time.sleep(3)
    say("second ended:", json.dumps(now)[:2000])
    check("the second computer is set up", now["state"] == "ready")


# ---- runs

def listing():
    return page.get("/api/runs")


def start(key):
    row = next(r for r in listing()["runs"] if r["id"] == key)
    page.post("/api/runs/start", {"id": key, "revision": row["revision"], "stop": None})
    shown, end = "", time.monotonic() + 1200
    while time.monotonic() < end:
        try:
            now = page.get("/api/runs/start")
        except (night.Refused, OSError, night.HTTPException, ValueError):
            time.sleep(1)
            continue
        line = json.dumps([now["state"], [s["words"] for s in now["steps"] if s["state"] == "now"], now["problem"]])
        if line != shown:
            shown = line
            say("start:", line[:1500])
        if now["state"] != "working":
            return now["state"] == "done"
        time.sleep(1)
    return False


class Two:
    """The open run and the other one of its pair."""

    def __init__(self):
        pair = page.get("/api/life")["pair"]
        self.pair, self.here = pair, pair["here"]
        self.ids = [one["run"] for one in pair["members"]]
        self.names = {}

    def of(self, place):
        key = self.ids[place]
        return {} if key == self.here else {"run": key}

    def get(self, place, path, **query):
        return page.get(path, **self.of(place), **query)

    def post(self, place, path, body=None):
        return page.post(path, {**(body or {}), **self.of(place), **self.named(place)})

    def named(self, place):
        if place not in self.names:
            headers, _ = page._page("GET", f"/api/internet?run={self.ids[place]}" if self.of(place) else "/api/internet")
            self.names[place] = headers.get("X-Window-Run") or ""
        return {"for_run": self.names[place]}

    def status(self, place):
        named = {"run": self.ids[place], **self.named(place)} if self.of(place) else {"run": self.named(place)["for_run"]}
        return page.get("/api/poll", **named, after=2147483647)["status"]

    def tell(self, place, steps):
        self.count = getattr(self, "count", int(time.time()) % 100000) + 1
        words = f"DO{self.count} {json.dumps(steps)}"
        self.post(place, "/api/send", {"text": words, "attachment": None, "pictures": [], "message_id": os.urandom(16).hex()})
        return self.count

    def folder(self, place):
        for life in DATA.glob("storage/**/life.toml"):
            if self.ids[place] in (life.parent / "run.json").read_text("utf-8") if (life.parent / "run.json").is_file() else False:
                return life.parent
        return None


def database(name):
    for file in DATA.rglob("life.db"):
        if name in str(file):
            return file


def items(file, where="1", *given):
    with closing(sqlite3.connect(f"file:{Path(file).as_posix()}?mode=ro", uri=True, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute(f"SELECT id, kind, source, text, meta FROM items WHERE {where} ORDER BY id", given)]


def the_two_files():
    """life.db of the two runs of the pair, by what each was told."""
    return [file for file in DATA.rglob("life.db")]


def main():
    OUT.mkdir(exist_ok=True)
    python = str(ROOT / ".venv/Scripts/python.exe")
    subprocess.Popen([python, "-B", str(ROOT / "live/puppet.py"), str(PORT), str(OUT / "puppet.log")], creationflags=0x08000000 | 0x200,
                     stdout=open(OUT / "puppet.out", "w"), stderr=subprocess.STDOUT)
    for part in PARTS[sys.argv[1]] if len(sys.argv) > 1 else PARTS["all"]:
        say("=====", part.__name__)
        try:
            part()
        except SystemExit:
            raise
        except Exception:
            check(part.__name__, False, traceback.format_exc())


PARTS = {"setup": [setup, second_computer]}
PARTS["all"] = PARTS["setup"]

if __name__ == "__main__":
    try:
        main()
    finally:
        print("\n==== RESULTS")
        for what, good in results:
            print("ok  " if good else "BAD ", what)
    sys.exit(0 if results and all(good for _, good in results) else 1)
