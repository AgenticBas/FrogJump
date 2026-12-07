#!/usr/bin/env python3
"""Invitation link test: host creates a room, a second page opens ?raum=CODE&mp=local,
enters a nickname and lands directly in the room. Uses the local transport."""
import functools, http.server, os, socketserver, sys, threading
from playwright.sync_api import sync_playwright

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=REPO))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/index.html"
errors, ok = [], True

def check(cond, msg):
    global ok
    print(("OK   " if cond else "FAIL ") + msg)
    ok = ok and cond

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 390, "height": 844})
    A = ctx.new_page(); A.on("pageerror", lambda e: errors.append(str(e)))
    A.goto(URL + "?mp=local")
    A.click("#bMp"); A.fill("#mpName", "Anna"); A.click("#ovMpName .btn")
    A.wait_for_selector("#ovMpList.show")
    A.click("#ovMpList .btn:not(.alt) >> nth=0")   # Raum erstellen
    A.wait_for_selector("#ovMpCreate.show"); A.click("#ovMpCreate .btn:not(.alt) >> nth=0")
    A.wait_for_selector("#ovMpRoom.show")
    code = A.evaluate("FJMP.state().code")
    link = A.evaluate(f"(() => {{ const u = new URL(location.href); return location.origin + location.pathname + '?raum={code}&mp=local'; }})()")
    A.evaluate("navigator.clipboard.writeText = t => { window.__copied = t; return Promise.resolve(); }; delete navigator.share")
    A.click(".mp-invite")
    A.wait_for_function("window.__copied", timeout=3000)
    copied = A.evaluate("window.__copied")
    check(f"?raum={code}" in copied, f"invite text contains link: {copied}")

    B = ctx.new_page(); B.on("pageerror", lambda e: errors.append(str(e)))
    B.add_init_script("localStorage.removeItem('frogjump.name'); localStorage.removeItem('frogjump.mpname')")   # same browser storage as A: start as a new device without a name
    B.goto(link)
    B.wait_for_selector("#ovMpName.show", timeout=5000)
    check(code in B.inner_text("#ovMpName"), "invited page shows the room code")
    B.fill("#mpName", "Ben"); B.click("#ovMpName .btn")
    B.wait_for_selector("#ovMpRoom.show", timeout=8000)
    check(B.evaluate("FJMP.state().code") == code, "joined the invited room directly")
    check("raum=" not in B.url, f"invite removed from address bar: {B.url}")
    A.wait_for_function("document.querySelectorAll('.mp-players li').length === 2", timeout=5000)
    check(True, "host sees 2 players")
    b.close()
srv.shutdown()
print("errors:", errors or "none")
sys.exit(0 if ok and not errors else 1)
