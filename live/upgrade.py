"""The published 1.2.2 on an empty Windows, with a run that has a Link, and then this version's installer over it.
   python upgrade.py <published setup.exe> <new setup.exe> <new version>"""
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

os.environ["GITHUB_ACTIONS"] == "true" or sys.exit("only for a throwaway machine")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import live  # noqa: E402
from live import check, items, say, until  # noqa: E402

OLD, NEW, NEXT = sys.argv[1:4]
NAME = "Luda Persistence Harness"
LOCAL = Path(os.environ["LOCALAPPDATA"])
HOME, DATA = LOCAL / "Programs" / NAME, LOCAL / NAME
live.DATA = DATA
live.page = page = live.Page(DATA)
SILENT = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]


def current():
    return (HOME / "current.txt").read_text("utf-8").split()


def open_it():
    subprocess.Popen([HOME / f"{NAME}.exe", "--hidden"])
    until("the program", lambda: page.up() or None, 90)


def status():
    return page.get("/api/poll", run=page.get_name(), after=2147483647)["status"]


live.Page.get_name = lambda self: self._page("GET", "/api/internet")[0].get("X-Window-Run") or ""
counted = [int(time.time()) % 100000]


def tell(steps):
    counted[0] += 1
    page.post("/api/send", {"text": f"DO{counted[0]} {json.dumps(steps)}", "attachment": None, "pictures": [], "message_id": os.urandom(16).hex()})
    return counted[0]


def main():
    live.OUT.mkdir(exist_ok=True)
    subprocess.Popen([sys.executable, "-B", str(live.ROOT / "live/puppet.py"), str(live.PORT), str(live.OUT / "puppet.log")], creationflags=0x08000000 | 0x200,
                     stdout=open(live.OUT / "puppet.out", "w"), stderr=subprocess.STDOUT)
    live.relay()
    check("the published 1.2.2 installs", subprocess.run([OLD, *SILENT], timeout=300).returncode == 0)
    say("installed:", current())
    open_it()
    live.setup(computer=False)
    row = page.get("/api/runs")["runs"][0]
    say("run:", json.dumps(row)[:700])
    if not status()["running"]:
        check("a run starts in 1.2.2", live.start(row["id"]))
    until("running", lambda: status()["running"], 300)
    count = tell([["link_read", {}]])
    file = until("its file", lambda: live.file_told(count), 120)
    far = live.Far("outside")
    now = page.post("/api/peer/invite", {"relay": f"http://127.0.0.1:{live.RELAY_PORT}", "key": live.KEY, "name": "Far"})
    far.accept(now["connection"]["invitation"])
    far.work()
    now = until("the code", lambda: (c := page.get("/api/peer")["connection"]) and c["state"] == "asked" and c, 60)
    page.post("/api/peer/approve", {"id": now["id"], "code": now["code"]})
    until("open", lambda: far.work() and far.row["state"] == "open", 60)
    page.post("/api/power/stop", {})
    until("stopped", lambda: not status()["running"], 300)
    page.post("/api/power/start", {})
    until("the tools", lambda: page.get("/api/peer")["connection"]["offered"], 200)
    far.say("Five old herons from before the update.")
    until("waiting", lambda: items(file, "kind='wake' AND text LIKE '%other AI: 1 text not read%'"), 120)
    tell([["link_read", {}], ["link_send", {"text": "An answer from before the update."}]])
    until("the answer", lambda: far.got(), 200)
    far.say("Six herons that nobody has read yet.")
    until("waiting", lambda: len(items(file, "kind='peer_in'")) == 2, 200)
    time.sleep(65)  # (the least time between two sent)
    say("kinds in 1.2.2:", sorted({r["kind"] for r in items(file)}))
    check("a run with a Link works in 1.2.2", len(items(file, "kind='peer_in'")) == 2 and len(items(file, "kind='peer_out'")) == 1)
    page.post("/api/power/stop", {})
    until("stopped", lambda: not status()["running"], 300)
    (DATA / "mine.txt").write_text("kept")

    gone = subprocess.run([HOME / current()[0] / "Host.exe", "--quit"], timeout=300, cwd=HOME / current()[0])
    say("quit:", gone.returncode)
    check("this version's installer goes over it", subprocess.run([NEW, *SILENT], timeout=300).returncode == 0)
    say("installed:", current())
    check("the new version is in use", current()[0] == f"app-{NEXT}", current())
    page.a_run, page._entry = False, None
    open_it()
    until("its page", lambda: page.get("/api/life"), 120)
    page.a_run = True
    check("the data is still there", (DATA / "mine.txt").read_text() == "kept")
    rows = page.get("/api/runs")["runs"]
    say("runs:", json.dumps(rows)[:900])
    check("the old run is in the list", [r["id"] for r in rows] == [row["id"]])
    last = items(file)[-1]["id"]
    talk = page.get("/api/peer/talk", id=now["id"])
    check("its Link conversation is there", "Five old herons" in json.dumps(talk) and "before the update" in json.dumps(talk), talk)
    check("the old run starts in the new version", live.start(row["id"]))
    until("running", lambda: status()["running"], 300)
    tell([["link_read", {}], ["link_send", {"text": "An answer from after the update."}]])
    said = until("link_read", lambda: live.results_of(file, "link_read", last), 200)[-1]
    check("it reads the text that waited, marked as from outside", "\n> Six herons that nobody has read yet." in said, said)
    answers = until("the new answer", lambda: len(a := far.got()) > 1 and a, 200)
    check("and answers through the same Link", answers == ["An answer from before the update.", "An answer from after the update."], answers)
    far.say("Seven herons after the update.")
    until("the next one", lambda: items(file, "id>? AND kind='link_in'", last), 200)
    say("kinds after it:", sorted({r["kind"] for r in items(file, "id>?", last)}))
    check("its new texts have Link's own names", {r["kind"] for r in items(file, "id>? AND (kind LIKE 'peer%' OR kind LIKE 'link%')", last)} == {"link_in", "link_out"})
    shown = items(file, "kind='error' AND id>?", last)
    check("no error in the run", not shown, shown)
    page.post("/api/power/stop", {})
    until("stopped", lambda: not status()["running"], 300)
    check("it quits", subprocess.run([HOME / f"app-{NEXT}" / "Host.exe", "--quit"], timeout=300, cwd=HOME / f"app-{NEXT}").returncode == 0)


try:
    main()
except BaseException:
    check("to the end", False, traceback.format_exc())
    for file in DATA.rglob("life.db"):
        say(file.parent.parent.name, json.dumps([[r["kind"], (r["text"] or "")[:200]] for r in items(file)[-25:]]))
    print((live.OUT / "puppet.log").read_text("utf-8")[-3000:])
    for log in sorted((DATA / "logs").glob("*")):
        print("----", log.name, "\n", log.read_text("utf-8", "replace")[-3000:])
finally:
    print("\n==== RESULTS")
    for what, good in live.results:
        print("ok  " if good else "BAD ", what)
sys.exit(0 if all(good for _, good in live.results) else 1)
