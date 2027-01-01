"""The page of the open pair in a real browser. Prints one JSON line with what it saw, then the pictures."""
import base64
import json
import sys
from playwright.sync_api import sync_playwright

address = sys.argv[1]
seen, faults, pictures = {}, [], {}
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1500, "height": 900}, bypass_csp=True)
    page.on("console", lambda m: faults.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: faults.append(f"page: {e}"))
    page.on("response", lambda r: faults.append(f"{r.status} {r.request.method} {r.url.split('?')[0]}") if r.status >= 400 else None)
    page.goto(address)
    page.wait_for_function("typeof Half !== 'undefined' && Half.other?.S.ready", timeout=60000)
    page.wait_for_timeout(3000)

    def picture(name):
        pictures[name] = base64.b64encode(page.screenshot(type="jpeg", quality=45)).decode()

    picture("halves")
    seen["halves"] = page.evaluate("[...document.querySelectorAll('.half')].map((h) => h.innerText.slice(0, 1500))")
    for tab in ("peer", "training"):
        for k in (0, 1):
            page.evaluate(f"openDrawer('{tab}', Halves.both[{k}])")
            page.wait_for_timeout(4000)
            seen[f"{tab} {k}"] = page.evaluate("document.getElementById('drawer').innerText.slice(0, 3000)")
            if tab == "peer":
                seen[f"peer name {k}"] = page.evaluate("document.querySelector('#drawer #peer-name')?.value")
            if k:
                picture(f"{tab} {k}")
    page.set_viewport_size({"width": 420, "height": 860})
    page.wait_for_timeout(1500)
    picture("narrow")
    browser.close()
print("SEEN " + json.dumps({"seen": seen, "faults": faults}))
for name, data in pictures.items():
    print(f"PICTURE {name} {data}")
