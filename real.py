"""The page of the branch in Edge, the program's own answers, and Windows' real dialog, worked by hand messages.
Run in the checkout of the branch. The run's own page around it is left out (app.js)."""
import ctypes, os, sys, tempfile, time
from ctypes import wintypes
from pathlib import Path

sys.path[:0] = [os.getcwd(), str(Path(__file__).resolve().parent)]
from app import models
import common
from common import *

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
data, mine = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp()).resolve() / "Modèles 模型"
import struct
t = lambda x: struct.pack("<Q", len(x)) + x
GGUF = b"GGUF" + struct.pack("<IQQ", 3, 0, 1) + t(b"general.architecture") + struct.pack("<I", 8) + t(b"llama") + bytes(64)
mine.mkdir(); (mine / "my-own-model.gguf").write_bytes(GGUF)
typed = mine.with_name("typed"); typed.mkdir(); (typed / "another.gguf").write_bytes(GGUF)
of = models.Models(data)
asker = [None]

common.answer, common.ROUTES = lambda *a: of.answer(*a, asker[0]), models.ROUTES
try:
    show()
    print("Edge", js("return navigator.userAgent.split(' ').pop()"), "| Windows", sys.getwindowsversion()[:3])
    ok("the box says it may stay empty", hint() == "Folder path, or leave empty to choose")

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

    of.answer("POST", "/api/models/folders", {"close": of._opened()[0]["id"]})
    asker[0] = object(); show(); sent.clear(); before = html()
    ok("another device gets the box as it was", hint() == "D:\\Models")
    click(BUTTON); time.sleep(2)
    ok("and an empty box asks nothing there and changes nothing", not sent and not dialogs() and html() == before)
    ok("asked all the same, the PC refuses", of.answer("POST", "/api/models/choose", {}, asker[0]) == (409, {"error": models.AT_THE_PC}) and not dialogs())
    asker[0] = None; show()

    click(BUTTON); until("the dialog once more", dialogs); of.stop()
    until("it ends with the program", lambda: not dialogs())
    ok("an open dialog ends with the program")
    print("ALL OK")
finally:
    end()
