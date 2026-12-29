"""The installer of the relay (relay/proxmox) on a real Proxmox VE 9, run as root on that host, which is
a machine made for this only: machine.sh. Python's own library is enough.

    try.py first    install, use, update, a broken update, Debian's updates, snapshot, backup, restore
    try.py menus    the same script answered by hand, in a terminal
    try.py after    what stands after the host was started again
"""

import base64
import contextlib
import hashlib
import json
import os
import pty
import re
import select
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
SERVED = Path("/root/served")
FROM = "http://10.10.10.1:8000/relay"
STATE = Path("/root/state.json")
# The script as it was in the repository persistence-harness-link, out of this repository's own history.
# Containers made with it ask that repository for updates.
EARLIER = "https://raw.githubusercontent.com/ludahomelab/persistence-harness/e4b877db56dc5f91ce18b1c69bf688ce0cf2dd4b/relay"
HOME = "https://raw.githubusercontent.com/ludahomelab/persistence-harness/main/relay"
# The two tools of community-scripts.org that owners run over all their containers, as they were on
# 29 December 2026.
THEIRS = "https://raw.githubusercontent.com/community-scripts/ProxmoxVE/29d7095466d1e60ae70dac0605e07a32135fb8a5"
CORE = "https://raw.githubusercontent.com/community-scripts/core/63a7e92e29c9e7c3afee64c5adbd36592e438535"
KEY = "/var/lib/harness-relay/access-key.txt"
failed = []


def sh(command, *, ok=True, env=None, seconds=900):
    done = subprocess.run(["bash", "-c", command], text=True, stdin=subprocess.DEVNULL, timeout=seconds,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=os.environ | (env or {}))
    if ok and done.returncode:
        raise AssertionError(f"{command}\nended with {done.returncode}:\n{done.stdout}")
    return done.stdout.strip() if ok else (done.returncode, done.stdout)


def inside(ct, command, **more):
    return sh(f"pct exec {ct} -- bash -c {json.dumps(command).replace('$', chr(92) + '$')}", **more)


def check(name, good, more=""):
    print(f"  {'ok  ' if good else 'FAIL'} {name}{f': {more}' if more != '' else ''}", flush=True)
    if not good:
        failed.append(name)


@contextlib.contextmanager
def part(name):
    print(f"\n== {name}", flush=True)
    began = time.time()
    try:
        yield
    except Exception:
        traceback.print_exc()
        failed.append(name)
    print(f"   ({time.time() - began:.0f} s)", flush=True)


def serve():
    """The files of the relay on the host's own address in place of GitHub, so that a test can change them."""
    shutil.rmtree(SERVED, ignore_errors=True)
    shutil.copytree(HERE / "relay", SERVED / "relay")

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("10.10.10.1", 8000), partial(Quiet, directory=str(SERVED)))
    threading.Thread(target=server.serve_forever, daemon=True).start()


def ask(at, method, path, token="", said=None, body=None):
    raw = body if body is not None else None if said is None else json.dumps(said).encode()
    request = urllib.request.Request(at + path, raw, method=method)
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=15) as answer:
            return answer.status, json.load(answer)
    except urllib.error.HTTPError as no:
        return no.code, json.load(no)


def mark(token):
    return hashlib.sha256(token.encode()).hexdigest()


def new_room(at, key, name):
    status, got = ask(at, "POST", "/v1/rooms", key, {"side": mark(name + "a"), "join": mark(name + "j"), "expires_in": 3600})
    assert status == 200, got
    path = f"/v1/rooms/{got['room']}"
    hello = base64.b64encode(b"hello").decode()
    status, got = ask(at, "POST", path + "/join", said={"join": name + "j", "side": mark(name + "b"), "hello": hello})
    assert status == 200, got
    return path


def put(at, room, name, text):
    status, got = ask(at, "POST", room + "/messages", name + "a", body=text.encode())
    assert status == 200, got


def waiting(at, room, name):
    status, got = ask(at, "GET", room + "/messages?wait=0", name + "b")
    return [base64.b64decode(m["body"]).decode() for m in got["messages"]] if status == 200 else status


def until(what, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        with contextlib.suppress(Exception):
            if got := what():
                return got
        time.sleep(1)
    return None


def address(ct):
    return until(lambda: sh(f"pct exec {ct} -- ip -4 -o addr show dev eth0 scope global 2>/dev/null | awk '{{sub(\"/.*\",\"\",$4); print $4}}'"), 180)


def alive(at):
    return until(lambda: ask(at, "GET", "/health")[1].get("relay") == "persistence-harness-relay")


def version(at):
    return ask(at, "GET", "/health")[1]["release"]


ONE_LINE = f'bash -c "$(curl -fsSL {FROM}/proxmox/create.sh)"'


def install(**given):
    return sh(ONE_LINE, ok=False, env={"RELAY_FROM": FROM, "relay_yes": "1"} | given)


def host_jobs():
    """What a script could leave behind on the host: scheduled jobs, services, programs."""
    return sh("crontab -l 2>/dev/null; ls -R /etc/cron* /etc/systemd/system /usr/local /root/.ssh 2>/dev/null | sort; "
              "systemctl list-unit-files --no-legend | grep -v pve-container | sort")


def first():
    ct = 100
    with part("Installing without questions"):
        before = host_jobs()
        code, said = sh(f"umask 077; {ONE_LINE}", ok=False, env={"RELAY_FROM": FROM, "relay_yes": "1"})
        print(said)
        check("it ends well", code == 0, code)
        if code:
            print(sh("journalctl -u dnsmasq -n 15 --no-pager; cat /etc/resolv.conf; ip -br a; iptables -t nat -S; sysctl net.ipv4.ip_forward; "
                     "pct exec 100 -- bash -c 'cat /etc/resolv.conf; ip r; ping -c1 -W2 10.10.10.1; ping -c1 -W2 10.0.2.3; "
                     "getent hosts deb.debian.org; tail -30 /var/log/harness-relay-setup.log'", ok=False)[1])
            sys.exit("Nothing to go on with.")
        ct = int(re.search(r"in container (\d+)", said)[1])
        config = sh(f"pct config {ct}")
        print(config)
        for wanted in ("unprivileged: 1", "onboot: 1", "tags: harness-relay", "features: nesting=1", "memory: 512"):
            check(wanted, wanted in config)
        key = inside(ct, f"cat {KEY}")
        at = f"http://{address(ct)}:8787"
        check("it told the address and the key", at in said and key in said)
        check("the key is not in what Proxmox shows of the container", key not in config)
        check("nothing else is left on the host", before == host_jobs())
        check("the template that was downloaded is gone", "debian-13" not in sh("pveam list local"))
        print(sh("pvesm status; lvs --noheadings -o lv_name,lv_size,data_percent pve"))
    STATE.write_text(json.dumps({"ct": ct, "key": key}))
    with part("Inside the container"):
        print(inside(ct, "df -h / | tail -1; du -shx /; free -m | sed -n 2p; cat /etc/debian_version; python3 --version; "
                         "ps -eo user,rss,args --sort=-rss | head -12; ss -ltnup; ls -la /var/lib/harness-relay"))
        check("no service failed", (left := inside(ct, "systemctl --failed --no-legend --plain")) == "", left)
        check("the system is running", (now := inside(ct, "systemctl is-system-running || true")) == "running", now)
        check("the relay is not root", inside(ct, "ps -o user= -C python3") not in ("", "root"))
        check("only the relay can read the key", inside(ct, f"stat -c %a:%U {KEY}") == "600:harness-relay")
        check("Debian's own programs can read /etc", inside(ct, "stat -c %a /etc") == "755")
        others = inside(ct, "ss -H -ltn | awk '{print $4}' | grep -v ':8787$' | grep -v '^127\\|^\\[::1' || true")
        check("nothing else can be reached from the network", others == "", others)
        check("relay-info shows both", key in (info := inside(ct, "relay-info")) and at in info, info)
        check("the console opens a root shell", "agetty" not in inside(ct, "ps -eo tty,args | grep pts/1 | head -3"),
              inside(ct, "ps -eo tty,user,args | grep 'pts/[12]' || true"))
    with part("Messages, and a restart of the container"):
        room = new_room(at, key, "one")
        for text in ("first", "second"):
            put(at, room, "one", text)
        stands = waiting(at, room, "one")
        check("messages wait", stands[-2:] == ["first", "second"], stands)
        sh(f"pct reboot {ct}")
        at = f"http://{address(ct)}:8787"
        check("the relay is back by itself", alive(at))
        check("the messages still wait", waiting(at, room, "one") == stands)
    with part("Updates"):
        inside(ct, "sed -i 's/^#RELAY_KEEP_DAYS=7/RELAY_KEEP_DAYS=6/' /etc/harness-relay.env && systemctl restart harness-relay")
        update = f"RELAY_FROM={FROM} update"
        code, said = inside(ct, update, ok=False)
        check("the same version", code == 0 and "up to date" in said, said)
        program = SERVED / "relay/relay.py"
        old = program.read_text()
        program.write_text(old.replace('RELEASE = "1.0.0"', 'RELEASE = "9.9.1"'))
        code, said = inside(ct, update, ok=False)
        check("a new version", code == 0 and version(at) == "9.9.1", said)
        check("the key, the messages and the settings are kept", inside(ct, f"cat {KEY}") == key and
              waiting(at, room, "one") == stands and "RELAY_KEEP_DAYS=6" in inside(ct, "cat /etc/harness-relay.env"))
        program.write_text(old.replace('RELEASE = "1.0.0"', 'RELEASE = "9.9.2"').replace(
            "    server = Server(relay)\n", '    relay.db.execute("DELETE FROM messages")\n    raise SystemExit("broken")\n'))
        code, said = inside(ct, update, ok=False)
        check("a broken version is taken back", code == 1 and "old one runs again" in said, said)
        check("with everything it had", alive(at) and version(at) == "9.9.1" and waiting(at, room, "one") == stands)
        program.write_text("<html>not found</html>")
        code, said = inside(ct, update, ok=False)
        check("something else than the relay is refused", code == 1 and version(at) == "9.9.1", said)
        code, said = inside(ct, "RELAY_FROM=http://10.10.10.1:9 update", ok=False)
        check("no internet", code == 1 and "Nothing was changed" in said, said)
        inside(ct, "fallocate -l $(($(df -Pk / | awk 'NR==2 {print $4}') - 9000))K /root/full")
        program.write_text(old.replace('RELEASE = "1.0.0"', 'RELEASE = "9.9.3"'))
        code, said = inside(ct, update, ok=False)
        check("a full disk", code == 1 and version(at) == "9.9.1" and waiting(at, room, "one") == stands, said)
        inside(ct, "rm /root/full")
        program.write_text(old)
        check("nothing is left lying around", (left := inside(ct, "ls -d /var/lib/harness-relay-* /tmp/tmp.* 2>/dev/null || true")) == "", left)
        check("no service failed", (left := inside(ct, "systemctl --failed --no-legend --plain")) == "", left)
    with part("The updaters of community-scripts.org"):
        since = inside(ct, "systemctl show -p MainPID --value harness-relay")
        sh(f"curl -fsSL -o /root/lxcs.sh {THEIRS}/tools/pve/update-lxcs-cron.sh && curl -fsSL -o /root/apps.sh {THEIRS}/tools/pve/update-apps.sh")
        print(said := sh("bash /root/lxcs.sh")[-1500:])
        check("Debian's updates run", "Updating" in said and "Error" not in said)
        check("the relay went on", inside(ct, "systemctl show -p MainPID --value harness-relay") == since)
        inside(ct, "apt-get install -y --reinstall python3.13-minimal libpython3.13-minimal libpython3.13-stdlib", seconds=300)
        check("a new Python: the relay starts again by itself", alive(at) and
              inside(ct, "systemctl show -p MainPID --value harness-relay") != since)
        check("and runs nothing old", inside(ct, "grep -c '(deleted)' /proc/$(systemctl show -p MainPID --value harness-relay)/maps || true") == "0")
        check("no packages are kept", inside(ct, "ls /var/cache/apt/archives/*.deb 2>/dev/null || true") == "")
        quiet = {"DIAGNOSTICS": "no", "COMMUNITY_SCRIPTS_CORE_URL": CORE, "TERM": "xterm", "var_backup": "no", "var_unattended": "yes",
                 "var_skip_confirm": "yes", "var_continue_on_error": "yes", "var_auto_reboot": "yes"}
        code, said = sh("bash /root/apps.sh", ok=False, env=quiet | {"var_container": "all"})
        check("their app updater for all containers leaves it alone", "No containers matched" in said, said[-400:])
        code, said = sh("bash /root/apps.sh", ok=False, env=quiet | {"var_container": str(ct)})
        check("asked for by number, it skips it", "Could not detect a valid service name" in said, said[-900:])
        check("the relay is as it was", alive(at) and waiting(at, room, "one") == stands)
    with part("Snapshot, backup, restore"):
        sh(f"pct snapshot {ct} before")
        put(at, room, "one", "after the snapshot")
        late = new_room(at, key, "late")
        sh(f"pct stop {ct} && pct rollback {ct} before && pct start {ct}")
        at = f"http://{address(ct)}:8787"
        check("a snapshot goes back", alive(at) and waiting(at, room, "one") == stands)
        check("a connection made after it is unknown", waiting(at, late, "late") == 403)
        sh(f"pct delsnapshot {ct} before")
        for mode in ("snapshot", "suspend", "stop"):
            sh(f"vzdump {ct} --mode {mode} --storage local --compress zstd")
            check(f"the relay runs after a backup ({mode})", alive(at))
        backup = sh("pvesm list local --content backup | awk 'NR>1 {print $1}' | sort | head -1")
        sh(f"pct stop {ct} && pct destroy {ct} --purge 1")
        check("removing leaves nothing", sh("lvs --noheadings -o lv_name pve | grep -v data || true") == "" and
              sh("pct list") == "", sh("lvs pve; pct list"))
        sh(f"pct restore {ct} {backup} --storage local-lvm && pct start {ct}")
        at = f"http://{address(ct)}:8787"
        check("a backup comes back whole", alive(at) and waiting(at, room, "one") == stands and inside(ct, f"cat {KEY}") == key)
        config = sh(f"pct config {ct}")
        check("and starts by itself with the host", "onboot: 1" in config and "unprivileged: 1" in config)
        sh("rm -f /var/lib/vz/dump/*")
    with part("What can go wrong while installing"):
        code, said = install(var_ctid=str(ct))
        check("a number that is taken", code == 1 and "is taken" in said, said)
        code, said = install(var_net="10.10.10.50/24")
        check("a fixed address without a router", code == 1 and "var_gateway" in said, said)
        code, said = install(var_disk="9999")
        check("a disk that is too large", code == 1 and sh("pct list | wc -l") == "2", said)
        code, said = install(var_container_storage="nowhere")
        check("a storage that is not there", code == 1 and "nowhere" in said, said)
        began = time.time()
        code, said = install(var_net="10.10.99.50/24", var_gateway="10.10.99.1", var_ctid="190")
        check("no internet in the container", code == 1 and "internet" in said and "still there" in said, said)
        check("and it does not take long to say so", time.time() - began < 150, round(time.time() - began))
        check("the template it downloaded is gone all the same", "debian-13" not in sh("pveam list local"))
        sh("pct stop 190 && pct destroy 190")
    STATE.write_text(json.dumps({"ct": ct, "key": key, "room": room, "stands": stands}))


class Terminal:
    """A person at the Shell of Proxmox: what is on the screen, and keys."""

    def __init__(self, command, env):
        self.seen = ""
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execvpe("bash", ["bash", "-c", command], os.environ | {"TERM": "xterm-256color", "COLUMNS": "100", "LINES": "40"} | env)
        import fcntl
        import struct
        import termios
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 100, 0, 0))

    def _read(self, wait):
        if not select.select([self.fd], [], [], wait)[0]:
            return True
        try:
            part = os.read(self.fd, 65536).decode(errors="replace")
        except OSError:
            return False
        self.seen += re.sub(r"\x1b(\[[0-9;?]*[A-Za-z]|[()][A-Z0-9]|[=>])", "", part)
        return True

    def see(self, words, seconds=60):
        end = time.time() + seconds
        while words not in self.seen:
            if time.time() > end or not self._read(1):
                raise AssertionError(f"{words!r} did not come. On the screen:\n{self.seen[-3000:]}")
        self.seen = self.seen.split(words, 1)[1]
        end = time.time() + 0.7
        while time.time() < end:
            self._read(0.1)

    def key(self, keys):
        os.write(self.fd, keys.encode())
        time.sleep(0.3)

    def write(self, text):
        self.key("\x15" + text + "\r")  # Ctrl+U: empty the field first

    def ends(self, seconds=600):
        end = time.time() + seconds
        while time.time() < end and self._read(1):
            pass
        return os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])


DOWN, RIGHT, ESC = "\x1b[B", "\t", "\x1b"


def menus():
    env = {"RELAY_FROM": FROM}
    code, said = sh(f'bash -c "$(curl -fsSL {EARLIER}/proxmox/create.sh)"', ok=False, env={"RELAY_FROM": EARLIER, "relay_yes": "1"})
    print(said)
    assert code == 0, "There is nothing to try the menus with."
    known = 100
    with part("A relay made by the earlier repository's script moves here, from the menu"):
        elsewhere = "grep -rl persistence-harness-link /etc /usr/bin /usr/local /opt /root /var/lib/harness-relay 2>/dev/null | sort | xargs"
        there = inside(known, elsewhere)
        check("it asks the earlier repository for updates", "/usr/bin/update" in there, there)
        at, key = f"http://{address(known)}:8787", inside(known, f"cat {KEY}")
        inside(known, "sed -i 's/^#RELAY_KEEP_DAYS=7/RELAY_KEEP_DAYS=6/' /etc/harness-relay.env && systemctl restart harness-relay")
        assert alive(at)
        room = new_room(at, key, "moves")
        put(at, room, "moves", "sent before")
        stands = waiting(at, room, "moves")
        settings = inside(known, "cat /etc/harness-relay.env")
        config = sh(f"pct config {known} | grep -v ^description")
        notes = "pvesh get /nodes/localhost/lxc/100/config --output-format json | python3 -c 'import json,sys; print(json.load(sys.stdin)[\"description\"])'"
        sh(f"pct set {known} --description \"$({notes}; echo; echo 'My own line: 100% ü \\ [x](y)')\"")
        noted = sh(notes)
        assert "persistence-harness-link" in noted and "My own line" in noted, noted
        t = Terminal(ONE_LINE, env)
        t.see("Update the relay in")
        t.key("\r")
        t.see("version 1.0.0", 90)
        check("it ends well", t.ends() == 0)
        check("nothing in it names the earlier repository", (left := inside(known, elsewhere)) == "", left)
        check("its update asks this repository", f"RELAY_FROM:-{HOME}}}" in inside(known, "cat /usr/bin/update"))
        check("the same address and key", alive(at) and inside(known, f"cat {KEY}") == key and at == f"http://{address(known)}:8787")
        check("the same connection and messages", waiting(at, room, "moves") == stands and "sent before" in stands, stands)
        put(at, room, "moves", "sent after")
        check("the connection goes on", waiting(at, room, "moves")[-1] == "sent after")
        check("the same settings", inside(known, "cat /etc/harness-relay.env") == settings and "RELAY_KEEP_DAYS=6" in settings)
        check("the same container", sh(f"pct config {known} | grep -v ^description") == config)
        check("in its notes only the guide's address is new",
              sh(notes) == noted.replace("persistence-harness-link", "persistence-harness"), sh(notes))
        code, said = inside(known, f"RELAY_FROM={FROM} update", ok=False)
        check("the next update finds nothing to do", code == 0 and "up to date" in said, said)
        check("no service failed", (left := inside(known, "systemctl --failed --no-legend --plain")) == "", left)
    with part("A relay is there: update it from the menu"):
        t = Terminal(ONE_LINE, env)
        t.see("Update the relay in")
        t.key("\r")
        t.see("version 1.0.0", 90)
        check("it ends well", t.ends() == 0)
    with part("Going away changes nothing"):
        t = Terminal(ONE_LINE, env)
        t.see("Update the relay in")
        t.key(ESC)
        t.see("Nothing was changed")
        check("it ends well", t.ends() == 0)
    with part("Another one, with settings of its own"):
        t = Terminal(ONE_LINE, env)
        t.see("Update the relay in")
        t.key(DOWN + "\r")
        t.see("Pick ID, hostname, VLAN")
        t.key(DOWN + "\r")
        t.see("ID number of the container")
        t.write(str(known))
        t.see("is taken")
        t.key("\r")
        t.see("ID number of the container")
        t.write("150")
        t.see("hostname of the container")
        t.write("second relay!")
        t.see("hyphens only")
        t.key("\r")
        t.see("hostname of the container")
        t.write("second-relay")
        t.see("bridge (network)")
        t.key("\r")
        t.see("VLAN tag")
        t.write("5000")
        t.see("from 1 to 4094")
        t.key("\r")
        for question, given in (("VLAN tag", "20"), ("Its address", "10.10.20.50/24"), ("the router", "10.10.20.1"), ("DNS server", "10.10.20.1"),
                                ("port the relay", "8790"), ("Size of its disk", "3"), ("Memory in MB", "384"), ("Processor cores", "2")):
            t.see(question)
            t.write(given)
        t.see("Make this container?")
        t.key("\r")
        t.see("The relay is ready", 600)
        check("it ends well", t.ends() == 0)
        config = sh("pct config 150")
        print(config)
        check("as it was asked for", all(x in config for x in (
            "hostname: second-relay", "memory: 384", "cores: 2", "ip=10.10.20.50/24", "gw=10.10.20.1", "tag=20", "nameserver: 10.10.20.1", "size=3G")))
        check("the port too", alive("http://10.10.20.50:8790"))
        check("it is on that VLAN alone", "10.10.20.50" in sh("ip neigh show dev vmbr0.20") and "10.10.20.50" not in sh("ip neigh show dev vmbr0"),
              sh("ip neigh"))
    with part("A VLAN, with an address from its router"):
        code, said = install(var_ctid="151", var_hostname="third-relay", var_vlan="20")
        at = f"http://{address(151)}:8787"
        check("it ends well", code == 0 and "10.10.20." in at and at in said, said)
        check("the relay answers there", alive(at))
        sh("pct stop 151 && pct destroy 151")
    with part("Usual settings, a relay that does not work, and the offer to remove it"):
        program = SERVED / "relay/relay.py"
        old = program.read_text()
        program.write_text(old.replace("    server = Server(relay)\n", '    raise SystemExit("broken")\n'))
        sh("pvesm set local --content iso,vztmpl,backup,rootdir")
        t = Terminal(ONE_LINE, env)
        t.see("Update the relay in")
        t.key(DOWN * 2 + "\r")
        t.see("Usual settings")
        t.key("\r")
        t.see("Where should the container go?")
        t.key(DOWN + "\r")
        t.see("Make this container?")
        t.key("\r")
        t.see("is not finished", 600)
        t.key("\r")
        t.see("was removed")
        check("it says that it failed", t.ends() == 1)
        check("and leaves the others alone", sh("pct list | awk 'NR>1 {print $1}'").split() == [str(known), "150"], sh("pct list"))
        program.write_text(old)
    sh("pct stop 150 && pct destroy 150")


def after():
    s = json.loads(STATE.read_text())
    with part("After the host was started again"):
        if not until(lambda: "10.10.10.1" in sh("ip -br a"), 120):
            print(sh("ip -br a; cat /etc/network/interfaces; ls /etc/network /etc/network/interfaces.d; systemctl --failed; systemctl status networking home-network --no-pager; journalctl -b -u networking --no-pager | tail -20", ok=False)[1])
            raise AssertionError("The network of the test machine itself is not there.")
        at = f"http://{address(s['ct'])}:8787"
        check("the container and the relay came up by themselves", alive(at))
        print(sh("pct list; uptime"))
        check("the messages still wait", waiting(at, s["room"], "one") == s["stands"])
        check("no service failed", (left := inside(s["ct"], "systemctl --failed --no-legend --plain")) == "", left)


if __name__ == "__main__":
    print(sh("pveversion"))
    if sys.argv[1] != "after":
        serve()
    {"first": first, "menus": menus, "after": after}[sys.argv[1]]()
    print(f"\n{len(failed)} failed" + "".join(f"\n  {name}" for name in failed))
    sys.exit(bool(failed))
