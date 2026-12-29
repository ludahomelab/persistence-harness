"""The page of a checkout in Safari, with the answers of its own Mac app (macos/desktop.py). Throwaway.
    python mac_page.py <file for what the page holds>"""
import json, os, platform, sys, tempfile, time
from pathlib import Path
from types import SimpleNamespace
sys.path[:0] = [os.getcwd(), str(Path(__file__).resolve().parent)]
from app import models
from macos import desktop
import common
from common import *

data = Path(tempfile.mkdtemp())
app = SimpleNamespace(models=models.Models(data), data=data)
common.answer, common.ROUTES = lambda *a: desktop.model_page(app, *a, None), models.ROUTES
try:
    show()
    print("Mac", platform.mac_ver()[0], platform.machine(), "|", js("return navigator.userAgent.split(' ').slice(-2).join(' ')"))
    first = html(); sent.clear()
    ok("the box has no hint to leave it empty", hint() == "D:\\Models")
    click(BUTTON); time.sleep(2)
    ok("an empty box asks nothing and says nothing", not sent and said() == "" and not off() and html() == first)
    keys("#model-folder", "/tmp"); click(BUTTON)
    until("the Mac's answer", said)
    print("a typed folder:", said())
    Path(sys.argv[1]).write_text(json.dumps([hint(), first, html(), said()], indent=1), "utf-8")
    print("ALL OK")
finally:
    end()
