#!/usr/bin/env python3
"""Intro test: brand-new player gets the animated "So geht's" automatically (forced with ?intro=1, because
automated browsers skip it), the four films draw, the second visit goes straight to the menu, and a new
player arriving via an invitation sees the short film strip in the waiting room instead."""
import functools, http.server, os, socketserver, sys, threading
from playwright.sync_api import sync_playwright

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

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
    for name, vp, touch in [("phone", {"width": 390, "height": 844}, True), ("pc", {"width": 1440, "height": 900}, False)]:
        ctx = b.new_context(viewport=vp, has_touch=touch, is_mobile=touch)
        pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(URL + "?intro=1"); pg.wait_for_timeout(500)
        check(pg.evaluate("document.getElementById('ovHelp').classList.contains('show')"), f"{name}: intro opens on first visit")
        check(pg.inner_text("#hpPrev") == "Überspringen", f"{name}: first page offers skipping")
        # every scene draws at several moments without errors and paints something
        painted = pg.evaluate("""(() => { const c = document.createElement('canvas'); c.style.width = '300px'; document.body.appendChild(c);
          let n = 0; FILM_SCENES.forEach((s, k) => { for (let t = 0; t < s.len; t += 0.25) { filmDraw(c, k, t); n++; } });
          const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; c.remove(); return n > 0 && d[3] > 0; })()""")
        check(painted, f"{name}: all films draw")
        for _ in range(4): pg.click("#hpNext"); pg.wait_for_timeout(450)
        check(pg.inner_text("#hpNext") == "Los geht's!", f"{name}: last page says Los geht's")
        pg.click("#hpNext"); pg.wait_for_timeout(200)
        check(pg.evaluate("document.getElementById('ovMenu').classList.contains('show')"), f"{name}: then the menu")
        pg.reload(); pg.wait_for_timeout(400)
        check(pg.evaluate("document.getElementById('ovMenu').classList.contains('show')"), f"{name}: second visit opens the menu")
        pg.click("#bHelp"); pg.wait_for_timeout(200)
        check(pg.inner_text("#hpTitle") == "So geht's" and pg.inner_text("#hpPrev") == "Schließen", f"{name}: help button shows the normal help")
        ctx.close()

    # invitation: short strip in the waiting room, not the full intro
    ctx = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    A = ctx.new_page(); A.on("pageerror", lambda e: errors.append(str(e)))
    A.goto(URL + "?mp=local")
    A.click("#bMp"); A.fill("#mpName", "Anna"); A.click("#ovMpName .btn")
    A.wait_for_selector("#ovMpList.show"); A.click("#ovMpList .btn:not(.alt) >> nth=0")
    A.wait_for_selector("#ovMpCreate.show"); A.click("#ovMpCreate .btn:not(.alt) >> nth=0")
    A.wait_for_selector("#ovMpRoom.show"); code = A.evaluate("FJMP.state().code")
    check(not A.evaluate("!!document.getElementById('hpStrip')"), "no strip without ?intro=1 in automated browsers")
    B = ctx.new_page(); B.on("pageerror", lambda e: errors.append(str(e)))
    B.add_init_script("localStorage.removeItem('frogjump.name'); localStorage.removeItem('frogjump.mpname'); localStorage.removeItem('frogjump.intro')")
    B.goto(URL + f"?raum={code}&mp=local&intro=1")
    B.wait_for_selector("#ovMpName.show", timeout=5000)
    check(not B.evaluate("document.getElementById('ovHelp').classList.contains('show')"), "invitation skips the full intro")
    B.fill("#mpName", "Ben"); B.click("#ovMpName .btn")
    B.wait_for_selector("#ovMpRoom.show", timeout=8000); B.wait_for_timeout(300)
    check(B.evaluate("!!document.getElementById('hpStrip')"), "waiting room shows the film strip")
    cap0 = B.inner_text("#hpStrip .hp-cap")
    B.evaluate("for (const p of film.players) if (p.c.closest('#hpStrip')) p.t0 -= 99999"); B.wait_for_timeout(300)
    check(B.inner_text("#hpStrip .hp-cap") != cap0, "strip moves on to the next film")
    B.click("#hpStrip .card-x")
    check(not B.evaluate("!!document.getElementById('hpStrip')") and B.evaluate("localStorage.getItem('frogjump.intro')") == "1", "strip can be closed and counts as seen")
    b.close()
srv.shutdown()
print("errors:", errors or "none")
sys.exit(0 if ok and not errors else 1)
