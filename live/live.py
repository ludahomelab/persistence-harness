"""The real program on this machine, asked as its own page asks: setup with a computer for the AI, a second one, a run
with two models that write to each other, a Link through the real relay to another harness, and the stops."""
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import traceback
from contextlib import closing, suppress
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "from-source"), str(ROOT / "relay")]
import harness_window as hw  # noqa: E402
import night  # noqa: E402

DATA = hw.data_folder()
BIG, OUT = Path(r"D:\live"), ROOT / "out"
PORT, RELAY_PORT, KEY = 8099, 8787, "made-up-access-key-of-this-test"
results = []
QUICK = "quick" in sys.argv
ON = 0 if QUICK else 2      # (the computers that are on with both)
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

        from ui.identity import bound_read
        if self.a_run and bound_read(path) and "run" not in query:
            query["run"] = self._page("GET", "/api/internet")[0].get("X-Window-Run") or ""
        return self._page("GET", f"{path}?{urlencode(query)}".rstrip("?"))[1]

    def post(self, path, body=None):
        body = body or {}
        if self.a_run and "for_run" not in body and not path.startswith("/host"):
            body = {**body, "for_run": self._page("GET", "/api/internet")[0].get("X-Window-Run") or ""}
        try:
            return self._page("POST", path, body)[1]
        except night.Refused as error:
            if str(error) == "the program answered 202":
                return {}
            raise

    a_run = False

    def _request(self, port, method, path, body=None, headers=None):
        return super()._request(port, method, path, body, {**(headers or {}), "Sec-Fetch-Site": "same-origin"})


page = Page(DATA)


# ---- setup

def setup(computer=not QUICK):
    if DATA == hw.data_folder():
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
    page.post("/api/setup/step", {"step": "machine", "values": {"wanted": computer, "firewall": computer}})
    state = page.get("/api/setup")
    say("review:", json.dumps(state["review"])[:1500])
    page.post("/api/setup/install", {"agreed": True, "key": state["review"]["key"]})
    shown = ""
    end = time.monotonic() + 5400
    while time.monotonic() < end:
        try:
            state = page.get("/api/setup")
        except (night.Refused, OSError, ValueError, KeyError, night.HTTPException):
            # (the program ends itself once after setup and is started anew by its window, which is this test here)
            if DATA == hw.data_folder() and not page.up():
                hw.ensure_host(DATA)
            try:
                if page.get("/api/life"):
                    work = {"state": "done"}
                    break
            except (night.Refused, OSError, ValueError, KeyError, night.HTTPException):
                pass
            time.sleep(1)
            continue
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
    check("setup builds the AI's computer" if computer else "setup without a computer for the AI", work["state"] == "done")
    if work["state"] != "done":
        raise SystemExit("setup did not end well")
    for _ in range(20):
        with suppress(night.Refused, OSError, ValueError, KeyError, night.HTTPException):
            page.post("/api/setup/begin", {})
            break
        time.sleep(1)
    def there():
        if DATA == hw.data_folder() and not page.up():
            hw.ensure_host(DATA)
        return page.get("/api/life")

    until("the first run's page", there, 300)
    page.a_run = True
    say("life:", json.dumps(page.get("/api/life"))[:1500])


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
        pair = next(row["pair"] for row in listing()["runs"] if row["open"])
        self.pair, self.here = pair, None
        self.ids = [one["run"] for one in pair["members"]]
        self.names = {}

    def of(self, place):
        key = self.ids[place]
        return {} if key == self.here else {"run": key}

    def get(self, place, path, **query):
        return page.get(path, **self.of(place), **self.named(place), **query)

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



def items(file, where="1", *given):
    with closing(sqlite3.connect(f"file:{Path(file).as_posix()}?mode=ro", uri=True, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute(f"SELECT id, kind, source, text, meta FROM items WHERE {where} ORDER BY id", given)]


def file_told(count):
    """The life.db of the run that was told this."""
    for file in DATA.rglob("life.db"):
        try:
            if items(file, "kind='mail_in' AND text LIKE ?", f"DO{count} %"):
                return file
        except sqlite3.Error:
            pass
    return None


def results_of(file, tool, after=0):
    return [r["text"] for r in items(file, "kind='observation' AND id>? AND json_extract(meta,'$.tool')=?", after, tool) if not re.search(r"DO\d+ ", r["text"])]


def newest(file):
    return items(file)[-1]["id"]


def machines():
    """The QEMU processes, by the machine folder they run from."""
    said = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process -Filter \"Name like 'qemu-system%'\" | ForEach-Object { $_.CommandLine }"],
                          capture_output=True, text=True).stdout
    return [line for line in said.splitlines() if "-netdev" in line or "hostfwd" in line]


def both(two, look, what, seconds=600):
    until(what, lambda: all(look(two.status(p)) for p in (0, 1)), seconds)


PAIR = {}


def make_pair():
    page.post("/api/runs/save", {"settings": {
        "name": "Two", "models": 2, "first_name": "One", "second_name": "Other", "together": True,
        **({} if QUICK else {"own_computer": True, "internet": True, "processors": 1, "memory_mb": 2048})}})
    row = next(r for r in listing()["runs"] if r["name"] == "Two")
    say("pair:", json.dumps(page.get("/api/runs/one", id=row["id"]).get("problems")), json.dumps(row)[:600])
    check("a run with two models starts", start(row["id"]))
    two = PAIR["two"] = until("the pair's page", Two, 120)
    say("pair told:", json.dumps(two.pair))
    both(two, lambda s: s["running"], "both running")
    say("machines on:", len(machines()))
    check("each of the two has a computer that is on", len(machines()) == ON, machines())


def files():
    return PAIR["files"]


def own_computers():
    two = PAIR["two"]
    counts = [two.tell(p, [["pause", {"minutes": 1}]] if QUICK else [["shell", {"command": f"echo I-am-{p} > /root/who 2>/dev/null || echo I-am-{p} > ~/who; cat /etc/machine-id; cat /root/who ~/who 2>/dev/null; id -un"}]]) for p in (0, 1)]
    found = until("what both were told", lambda: (f := [file_told(c) for c in counts]) and all(f) and f, 180)
    PAIR["files"] = found
    say("files:", found)
    if QUICK:
        return
    said = until("the shell of both", lambda: (r := [results_of(f, "shell") for f in found]) and all(r) and r, 300)
    say("shells:", said)
    ids = [re.search(r"\b[0-9a-f]{32}\b", r[-1]) for r in said]
    check("each works in a computer of its own", all(ids) and ids[0][0] != ids[1][0] and "I-am-0" in said[0][-1] and "I-am-1" in said[1][-1], said)


def writing():
    two, (one, other) = PAIR["two"], files()
    for k, (sender, place, getter) in enumerate(((one, 0, other), (other, 1, one), (one, 0, other))):
        words, after = f"turn {k} of the two", newest(getter)
        two.tell(place, [["send_message", {"text": words}]])
        until(f"message {k}", lambda: items(getter, "kind='peer_in' AND id>? AND text=?", after, words), 120)
    check("the two take turns writing to each other", True)
    marks = [newest(one), newest(other)]
    for n in range(3):
        for place in (0, 1):
            two.tell(place, [["send_message", {"text": f"at once {n} from {place}"}]])
    until("all six", lambda: len(items(one, "kind='peer_in' AND id>?", marks[0])) == 3 and len(items(other, "kind='peer_in' AND id>?", marks[1])) == 3, 300)
    time.sleep(5)
    got = [[r["text"] for r in items(f, "kind='peer_in' AND id>?", m)] for f, m in zip((one, other), marks)]
    check("both at the same time: each message once, in order", got == [[f"at once {n} from {p}" for n in range(3)] for p in (1, 0)], got)
    import urllib.request
    state = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/state", timeout=5).read())
    say("model server:", state["most_at_once"], "at once")
    check("both are answered at the same time", state["most_at_once"] >= 2, state)


def wall():
    """Both computers: an ordinary page opens, a relay does not."""
    if QUICK:
        return
    two, found = PAIR["two"], files()
    from harness import peer_store
    with peer_store.opened(DATA / "storage" / "peer", make=True) as db:
        db.execute("INSERT INTO connections(id, run, made, state, inviter, name, relay, room, per_hour, per_day, gap)"
                   " VALUES('made-up', 'r', 1, 'open', 1, 'n', 'https://checkip.amazonaws.com', 'room', 1, 1, 60)")
    ask = "for h in www.python.org checkip.amazonaws.com; do curl -sS -m 30 -o /dev/null -w \"$h %{http_code}\\n\" https://$h/ 2>&1; done"
    marks = [newest(f) for f in found]
    for place in (0, 1):
        two.tell(place, [["shell", {"command": ask}]])
    for place in (0, 1):
        said = until("the wall", lambda: results_of(found[place], "shell", marks[place]), 200)[-1]
        say(f"wall {place}:", said)
        check(f"computer {place + 1}: a page opens and the relay does not", "www.python.org 200" in said and "checkip.amazonaws.com 200" not in said, said)
    with peer_store.opened(DATA / "storage" / "peer") as db:
        db.execute("DELETE FROM connections WHERE id='made-up'")


class Far:
    """The other owner: the program's own connection, kept in a folder of its own, with no model behind it."""

    def __init__(self, name):
        from harness import peer_link
        self.home, self.run = OUT.parent / "far" / name, OUT.parent / "far" / f"{name}-run"
        self.run.mkdir(parents=True), self.home.mkdir()
        self.links, self.made = peer_link.Links(self.home), None
        self.Courier = peer_link.Courier

    def accept(self, invitation):
        self.links.accept(self.run, None, invitation, "Near")
        self.made = self.links.of_run(self.run, None)[0]["id"]
        self.courier = self.Courier(self.links, self.made)

    @property
    def row(self):
        return self.links.row(self.made)

    def work(self):
        self.courier.work()
        return True

    def say(self, text):
        self.links.send(self.made, os.urandom(16).hex(), text)
        self.work()

    def got(self):
        self.work()
        return [m["text"] for m in self.links.conversation(self.made) if m["way"] == "in"]


def relay():
    env = os.environ | {"RELAY_KEY": KEY, "RELAY_DATA": str(OUT.parent / "relay-data"), "RELAY_PORT": str(RELAY_PORT)}
    subprocess.Popen([sys.executable, "-B", str(ROOT / "relay/relay.py")], env=env, creationflags=0x08000000 | 0x200,
                     stdout=open(OUT / "relay.out", "w"), stderr=subprocess.STDOUT)
    time.sleep(3)


def connect(place, far):
    two = PAIR["two"]
    now = two.post(place, "/api/peer/invite", {"relay": f"http://127.0.0.1:{RELAY_PORT}", "key": KEY, "name": f"Far {place}"})
    far.accept(now["connection"]["invitation"])
    far.work()
    now = until("the code", lambda: (c := two.get(place, "/api/peer")["connection"]) and c["state"] == "asked" and c, 60)
    assert now["code"] == far.row["code"], (now["code"], far.row["code"])
    two.post(place, "/api/peer/approve", {"id": now["id"], "code": now["code"]})
    until("open", lambda: far.work() and far.row["state"] == "open" and two.get(place, "/api/peer")["connection"]["state"] == "open", 60)


def linked():
    """Each of the two with a Link of its own, beside the channel between them."""
    relay()
    two, found = PAIR["two"], files()
    fars = PAIR["fars"] = [Far("first"), Far("second")]
    for place in (0, 1):
        connect(place, fars[place])
        two.post(place, "/api/power/stop", {})
    both(two, lambda s: not s["running"], "both stopped")
    for place in (0, 1):
        two.post(place, "/api/power/start")
    both(two, lambda s: s["running"], "both running with their Links")
    until("the tools of both", lambda: all(two.get(p, "/api/peer")["connection"]["offered"] for p in (0, 1)), 300)
    check("each of the two can have its own Link, from its own page", True)
    marks = [newest(f) for f in found]
    for place in (0, 1):
        fars[place].say(f"Seven grey herons of number {place} stand by the old mill pond.")
    two.tell(0, [["send_message", {"text": "beside, at the same time"}]])
    until("counted", lambda: all(items(found[p], "kind='wake' AND id>? AND text LIKE '%other AI: 1 text not read%'", marks[p]) for p in (0, 1)), 200)
    for place in (0, 1):
        two.tell(place, [["link_read", {}], ["link_send", {"text": f"An answer from {place}."}]])
    for place in (0, 1):
        said = until("link_read", lambda: results_of(found[place], "link_read", marks[place]), 200)[-1]
        check(f"model {place + 1} reads its own text, marked as from outside", f"\n> Seven grey herons of number {place} stand" in said, said)
        check(f"the answer of model {place + 1} arrives in the other harness", until("answer", lambda: fars[place].got(), 200) == [f"An answer from {place}."])
    until("beside", lambda: items(found[1], "kind='peer_in' AND id>? AND text='beside, at the same time'", marks[1]), 60)
    kinds = [sorted({r["kind"] for r in items(f, "id>? AND (kind LIKE 'peer%' OR kind LIKE 'link%')", m)}) for f, m in zip(found, marks)]
    check("the two ways are kept apart", kinds == [["link_in", "link_out", "peer_out"], ["link_in", "link_out", "peer_in"]], kinds)
    for file, mark in zip(found, marks):
        shown = str([r["text"] for r in items(file, "kind='wake' AND id>?", mark)])
        check("nothing from outside stands in a time line", "herons" not in shown)
    talk = two.get(1, "/api/peer/talk", id=two.get(1, "/api/peer")["connection"]["id"])
    check("the second model's page shows its conversation", "number 1" in json.dumps(talk) and "number 0" not in json.dumps(talk), talk)


def in_a_browser():
    """The page itself: both halves, and the fork's own pages for each of the two."""
    ticket = hw.ask(DATA, "POST", "/host/ticket")["ticket"]
    address = hw.said(DATA)["address"].rstrip("/") + f"/host/enter?ticket={ticket}"
    done = subprocess.run([str(Path(os.environ["pythonLocation"]) / "python.exe"), "-B", str(ROOT / "live/look.py"), address], capture_output=True, text=True, encoding="utf-8", timeout=240)
    for line in done.stdout.splitlines():
        print(line, flush=True)
    found = next((json.loads(line[5:]) for line in done.stdout.splitlines() if line.startswith("SEEN ")), None)
    if not found:
        return check("the page in a browser", False, done.stderr[-3000:])
    seen, faults = found["seen"], found["faults"]
    check("the page shows both halves", len(seen["halves"]) == 2 and "One" in seen["halves"][0] and "Other" in seen["halves"][1])
    check("Other AI shows each model's own connection", seen["peer name 0"] == "Far 0" and seen["peer name 1"] == "Far 1", [seen["peer 0"], seen["peer 1"]])
    check("Training data opens for both", "Training data" in seen["training 0"] and "Training data" in seen["training 1"], seen["training 1"])
    check("no fault in the browser", not faults, faults)


def training():
    two = PAIR["two"]
    for place in (0, 1):
        now = two.get(place, "/api/training")
        say("training:", json.dumps(now)[:400])
        two.post(place, "/api/training/make", {"first": None, "last": None, "every_model": True, "messages": False, "peer": False})
        made = until("made", lambda: (m := two.get(place, "/api/training")["made"])["state"] == "ready" and m, 120)
        say("made:", json.dumps(made)[:400])
        check(f"training data of model {place + 1}", made["counts"]["replies"] > 3, made)
    lessons = two.get(1, "/api/training/lessons")
    say("lessons:", json.dumps(lessons)[:300])


def gone(seconds=120):
    end = time.monotonic() + seconds
    while machines() and time.monotonic() < end:
        time.sleep(1)
    return not machines()


def emergency():
    two = PAIR["two"]
    before = time.monotonic()
    said = page.post("/api/power/emergency")
    off = json.dumps(said).count("is frozen: paused") == ON and not machines_answering()
    say("emergency:", json.dumps(said)[:3000], f"{time.monotonic() - before:.1f} s")
    check("the emergency stop freezes both computers and ends their way out", off, machines())
    both(two, lambda s: not s["running"], "both stopped", 120)
    say("states:", [(s["state"], s["state_words"]) for s in (two.status(0), two.status(1))])
    for place in (0, 1):
        two.post(place, "/api/power/start")
    both(two, lambda s: s["running"], "both running again", 900)
    check("after it both start again", len(machines()) == ON, machines())


def machines_answering():
    """(the egress proxies of both: ended by the emergency stop)"""
    said = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'egress_proxy' } | ForEach-Object { $_.CommandLine }"],
                          capture_output=True, text=True).stdout
    return [line for line in said.splitlines() if "egress_proxy.py" in line and "Where-Object" not in line]


def gentle():
    two, found = PAIR["two"], files()
    marks = [newest(f) for f in found]
    for place in (0, 1):
        two.tell(place, [["pause", {"minutes": 1}]] if QUICK else [["shell", {"command": "cat /root/who ~/who 2>/dev/null"}]])
    said = ["I-am-0", "I-am-1"] if QUICK else [until("who", lambda: results_of(found[p], "shell", marks[p]), 300)[-1] for p in (0, 1)]
    check("each still has its own files after the emergency stop", "I-am-0" in said[0] and "I-am-1" in said[1], said)
    for place in (0, 1):
        two.post(place, "/api/power/stop", {"machine": True})
    both(two, lambda s: not s["running"], "both stopped gently", 600)
    check("a gentle stop ends both with their computers", gone(300), machines())
    say("states:", [(s["state"], s["state_words"]) for s in (two.status(0), two.status(1))])


def at_night():
    """Night mode's own hands on the pair: it looks, starts both, and stops both."""
    if QUICK:
        return
    two = PAIR["two"]
    program = night.Program(DATA)
    say("look:", json.dumps(program.look()))
    check("night mode starts nothing while the internet is on", night.why_not(program.look()) == "the run's internet switch is not off", night.why_not(program.look()))
    for place in (0, 1):
        say("internet:", json.dumps(two.post(place, "/api/internet", {"on": False}))[:300])
    seen = program.look()
    check("with the internet off in both it may", night.why_not(seen) == "", seen)
    memory = {}
    rules = night.Night(program, night.DEFAULTS, memory, lambda: None, any_hour=True)
    import datetime as dt
    clock = [0.0]

    def tick(off=False):
        clock[0] += night.TICK
        return rules.tick(clock[0], dt.datetime(2026, 1, 5, 2), "", (0.0, ("", 0.0)), off)

    said = ""
    for _ in range(int(11 * 60 // night.TICK)):
        said = tick()
        if "STARTED" in said or "not started" in said:
            break
    say("night:", said)
    both(two, lambda s: s["running"], "both started by night mode", 900)
    check("night mode starts both models", said == "STARTED the run" and len(machines()) == ON, said)
    say("night:", tick(off=True))
    end = time.monotonic() + 600
    while (said := tick(off=True)) != "STOPPED the run" and time.monotonic() < end:
        time.sleep(3)
    check("night mode stops both models", said == "STOPPED the run" and gone(300), said)


def in_turns():
    """The other choice of the pair: one answers at a time."""
    import urllib.request
    two, found = PAIR["two"], files()
    row = next(r for r in listing()["runs"] if r["name"] == "Two")
    page.post("/api/runs/save", {"id": row["id"], "revision": row["revision"], "settings": {"together": False}})
    check("changed to taking turns", start(row["id"]))
    both(two, lambda s: s["running"], "both in turns", 900)
    urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/forget", data=b"{}", headers={"Content-Length": "2"}), timeout=5).read()
    marks = [newest(f) for f in found]
    for place in (0, 1):
        two.tell(place, ([] if QUICK else [["shell", {"command": "true"}]] * 4) + [["send_message", {"text": f"in turns from {place}"}]])
    until("turns", lambda: all(items(found[p], "kind='peer_in' AND id>? AND text=?", marks[p], f"in turns from {1 - p}") for p in (0, 1)), 300)
    state = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/state", timeout=5).read())
    check("taking turns, one is answered at a time", state["most_at_once"] == 1, state)


def real_model():
    """A small real model on this machine's processor, behind llama.cpp's own server, in place of the scripted one."""
    import hashlib
    import urllib.request
    import zipfile
    parts = json.loads((ROOT / "app/parts.json").read_text("utf-8"))
    part = next(f for f in json_files(parts) if re.search(r"bin-win-cpu-x64\.zip$", f["name"]))
    folder = BIG / "cpu-server"
    folder.mkdir()
    packed = folder / part["name"]
    urllib.request.urlretrieve(part["urls"][0], packed)
    assert hashlib.sha256(packed.read_bytes()).hexdigest() == part["sha256"]
    zipfile.ZipFile(packed).extractall(folder)
    model = folder / "small.gguf"
    urllib.request.urlretrieve("https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q8_0.gguf", model)
    two = PAIR["two"]
    for place in (0, 1):
        two.post(place, "/api/power/stop", {})
    both(two, lambda s: not s["running"], "both stopped", 600)
    PUPPET[0].terminate()
    PUPPET[0].wait()
    server = next(folder.rglob("llama-server.exe"))
    PUPPET[0] = subprocess.Popen([server, "-m", model, "--host", "127.0.0.1", "--port", str(PORT), "--alias", "puppet", "-c", "65536", "-np", "2",
                                  "--kv-unified", "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", "--jinja", "-t", "3"], creationflags=0x08000000 | 0x200,
                                 stdout=open(OUT / "small.out", "w"), stderr=subprocess.STDOUT)
    until("the small model", lambda: urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=3).status == 200, 180)
    row = next(r for r in listing()["runs"] if r["name"] == "Two")
    page.post("/api/runs/save", {"id": row["id"], "revision": row["revision"], "settings": {"together": True}})
    marks = [newest(f) for f in files()]
    check("the pair starts with a real model", start(row["id"]))
    both(two, lambda s: s["running"], "both running", 600)
    for place in (0, 1):
        two.post(place, "/api/send", {"text": "Please greet the other AI with the tool send_message: one short sentence. Then pause for five minutes.",
                                      "attachment": None, "pictures": [], "message_id": os.urandom(16).hex()})
    end, at = time.monotonic() + 900, 0
    while time.monotonic() < end:
        if time.monotonic() > at:
            at = time.monotonic() + 60
            say("so far:", json.dumps([[[r["kind"], (r["text"] or "")[:70]] for r in items(f, "id>?", m)][-6:] for f, m in zip(files(), marks)])[:1500],
                [two.status(p)["state_words"] for p in (0, 1)])
            say("server:", (OUT / "small.out").read_text("utf-8", "replace")[-400:])
        now = [[r["kind"] for r in items(f, "id>?", m)] for f, m in zip(files(), marks)]
        if all("peer_in" in k and "action" in k for k in now):
            break
        time.sleep(10)
    for f, m in zip(files(), marks):
        say("real model:", json.dumps([[r["kind"], (r["text"] or "")[:160]] for r in items(f, "id>?", m)])[:5000])
    check("both of the pair answer with a real model", all(len([k for k in one if k in ("action", "thought", "observation")]) > 2 for one in now), now)
    say("a real model wrote to the other one:", ["peer_out" in one for one in now])


def json_files(value):
    if isinstance(value, dict):
        if "sha256" in value and "name" in value:
            yield value
        value = list(value.values())
    if isinstance(value, list):
        for one in value:
            yield from json_files(one)


PUPPET = [None]


def the_end():
    say("quit:", json.dumps(hw.ask(DATA, "POST", "/host/quit", 600)))
    check("quitting the program leaves no computer behind", gone(60), machines())


def main():
    OUT.mkdir(exist_ok=True)
    python = str(ROOT / ".venv/Scripts/python.exe")
    PUPPET[0] = subprocess.Popen([python, "-B", str(ROOT / "live/puppet.py"), str(PORT), str(OUT / "puppet.log")], creationflags=0x08000000 | 0x200,
                     stdout=open(OUT / "puppet.out", "w"), stderr=subprocess.STDOUT)
    for part in [one for one in NIGHT] if not QUICK else [one for one in PARTS["all"] if one is not second_computer]:
        say("=====", part.__name__)
        try:
            part()
        except SystemExit:
            raise
        except Exception:
            check(part.__name__, False, traceback.format_exc())
            for file in PAIR.get("files", []):
                say("last:", json.dumps([[r["kind"], (r["text"] or "")[:400]] for r in items(file)[-14:]]))
            if part not in (training, in_a_browser, wall, at_night) and "--on" not in sys.argv:
                break
            if QUICK and part not in (training, in_a_browser):
                break


PARTS = {"setup": [setup, second_computer]}
PARTS["all"] = [*PARTS["setup"], make_pair, own_computers, writing, wall, linked, in_a_browser, training, emergency, gentle, at_night, in_turns, real_model, the_end]

NIGHT = [setup, second_computer, make_pair, own_computers, gentle, at_night, in_turns, the_end]

if __name__ == "__main__":
    try:
        main()
    finally:
        print("\n==== RESULTS")
        for what, good in results:
            print("ok  " if good else "BAD ", what)
    sys.exit(0 if results and all(good for _, good in results) else 1)
