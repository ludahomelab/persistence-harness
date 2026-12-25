"""Open or stop the program when it is run from this folder, without the installer.

    python harness_window.py open   start the background host if needed, open its page
    python harness_window.py stop   stop every run (saved), its computer, and the host

It does what the installed window program does (app/windows/Host.cs): it reads the
host's private file for the address and key, and asks over 127.0.0.1. Run it with the
Python that get-python.cmd makes, never as administrator. Standard library only.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import webbrowser
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LOG = Path(tempfile.gettempdir()) / "persistence-harness-host.log"
START_SECONDS = 90
QUIT_SECONDS = 300


def data_folder() -> Path:
    """Where the installed program keeps its data, so both would find the same runs."""
    name = json.loads((ROOT / "app" / "product.json").read_text("utf-8"))["name"]
    return Path(os.environ["LOCALAPPDATA"]) / name


def said(data: Path) -> dict:
    return json.loads((data / "host" / "host.json").read_text("utf-8"))


def ask(data: Path, method: str, path: str, seconds: float = 30) -> dict:
    """One request with the host's key, which goes to 127.0.0.1 only."""
    host = said(data)
    address = urlsplit(host["address"])
    if address.scheme != "http" or address.hostname != "127.0.0.1":
        raise ValueError("the host's address is not on this PC")
    body = b"{}" if method == "POST" else None
    headers = {"X-Host-Key": host["key"]}
    if body:
        headers["Content-Type"] = "application/json"
    connection = HTTPConnection("127.0.0.1", address.port, timeout=seconds)
    try:
        connection.request(method, path, body, headers)
        answer = connection.getresponse()
        text = answer.read()
        if answer.status != 200:
            raise ValueError(f"the host answered {answer.status}")
        return json.loads(text)
    finally:
        connection.close()


def answers(data: Path) -> bool:
    try:
        ask(data, "GET", "/host/state")
        return True
    except (OSError, ValueError, KeyError, HTTPException):
        return False


def start_host(data: Path) -> None:
    program = ROOT / ".venv" / "Scripts" / "pythonw.exe"
    if not program.is_file():
        raise SystemExit("Run get-python.cmd first.")
    # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP: it goes on when this window closes
    with open(LOG, "ab") as log:
        subprocess.Popen([str(program), "-B", "-m", "app.host", "--data", str(data)],
                         cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                         creationflags=0x00000008 | 0x00000200)


def ensure_host(data: Path, seconds: float = START_SECONDS) -> None:
    if answers(data):
        return
    print("Starting the program ...")
    start_host(data)
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        time.sleep(1)
        if answers(data):
            return
    raise SystemExit(f"It did not start. What it said is in {LOG}")


def edge() -> Path | None:
    """Microsoft Edge, which Windows 11 has."""
    for name in ("ProgramFiles(x86)", "ProgramFiles"):
        program = Path(os.environ.get(name, "")) / "Microsoft/Edge/Application/msedge.exe"
        if program.is_absolute() and program.is_file():
            return program
    return None


def is_ours(title: str, sort: str, name: str) -> bool:
    """Whether a window of this title and class is the page's own. A tab of a browser has the
    browser's name at the end of its title."""
    return sort == "Chrome_WidgetWin_1" and title.endswith(name)


def bring_back(name: str) -> bool:
    """Puts the page's window in front, if it is open already."""
    import ctypes
    from ctypes import wintypes as w

    user, found = ctypes.WinDLL("user32"), []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def look(window, _):
        title, sort = ctypes.create_unicode_buffer(300), ctypes.create_unicode_buffer(100)
        user.GetWindowTextW(w.HWND(window), title, 300)
        user.GetClassNameW(w.HWND(window), sort, 100)
        if user.IsWindowVisible(w.HWND(window)) and is_ours(title.value, sort.value, name):
            found.append(w.HWND(window))
        return not found

    user.EnumWindows(look, 0)
    if not found:
        return False
    if user.IsIconic(found[0]):
        user.ShowWindow(found[0], 9)          # SW_RESTORE
    user.SetForegroundWindow(found[0])
    return True


def show(address: str) -> str:
    """Opens the page in a window of its own, which has its own button in the taskbar. Without
    Edge it is a tab of the browser. Says which."""
    if program := edge():
        try:
            subprocess.Popen([str(program), f"--app={address}"], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=0x00000008)
            return "in its own window"
        except OSError:
            pass
    webbrowser.open(address)
    return "in your browser"


def show_icon(data: Path) -> None:
    """The icon beside the clock (icon.ps1). A second one ends by itself, and the program works
    without any."""
    shell = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
    shell /= "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        # CREATE_NO_WINDOW: it goes on when this window closes
        subprocess.Popen([str(shell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                          "-File", str(ROOT / "from-source" / "icon.ps1"), "-Data", str(data)],
                         cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=0x08000000)
    except OSError as error:
        print(f"The icon beside the clock could not be shown: {error.strerror}.")


def open_page(data: Path) -> None:
    # (a window left from before the host was started shows a page that has ended)
    if answers(data) and bring_back(data.name):
        show_icon(data)
        print("The page was open already. You can close this window.")
        return
    ensure_host(data)
    ticket = ask(data, "POST", "/host/ticket")["ticket"]
    address = said(data)["address"].rstrip("/")
    where = show(f"{address}/host/enter?ticket={quote(ticket)}")
    show_icon(data)
    print(f"The page is open {where}. You can close this one.")


def stop_all(data: Path) -> bool:
    # A run lives apart from the host, so a host is started if none answers: it finds it.
    ensure_host(data)
    print("Stopping and saving. This can take a few minutes ...")
    answer = ask(data, "POST", "/host/quit", QUIT_SECONDS)
    if answer.get("gone"):
        print("Stopped. The graphics card and memory are free.")
        return True
    print("NOT everything stopped. Still working:", ", ".join(answer.get("still", [])))
    print("Use 'Emergency stop.cmd' in the folder above this one.")
    return False


def main(argv: list) -> int:
    if argv == ["open"]:
        open_page(data_folder())
        return 0
    if argv == ["stop"]:
        try:
            return 0 if stop_all(data_folder()) else 1
        except (OSError, ValueError, KeyError, HTTPException) as error:
            print(f"The stop could not be asked for: {error}")
            print("Use 'Emergency stop.cmd' in the folder above this one.")
            return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
