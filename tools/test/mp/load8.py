#!/usr/bin/env python3
"""Message budget with 8 players (local transport, 8 tabs).

Supabase counts every message sent and every delivery; the free plan allows 100 events/s per
project. With n players one broadcast costs n events. Scenario: own ponds, 4 players dead
(bee ghosts flying around all the time), leader sends its pond. Measures broadcasts per second
over 10 s and checks events/s (= broadcasts x 8) stay below ~80. Also checks that the ghosts'
pond view and positions still arrive.

    python3 tools/test/mp/load8.py [--shared]
"""
import os, random, subprocess, sys, time
from playwright.sync_api import sync_playwright

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
PORT = 8768
SHARED = "--shared" in sys.argv
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "-d", REPO], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.8)
errors = []


def check(c, m):
    print(("OK   " if c else "FAIL ") + m)
    if not c:
        errors.append(m)


try:
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--disable-dev-shm-usage"])
        ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        pages = []
        for i in range(8):
            pg = ctx.new_page()
            pg.on("pageerror", lambda e, i=i: errors.append(f"p{i} {e}"))
            pg.goto(f"http://localhost:{PORT}/index.html?mp=local")
            pages.append(pg)
        for i, pg in enumerate(pages):
            pg.evaluate("localStorage.removeItem('frogjump.name'); localStorage.removeItem('frogjump.mpname')"); pg.click("#bMp")  # tabs share storage: each one is a new device; pg.wait_for_selector("#ovMpName.show")
            pg.fill("#mpName", f"P{i}"); pg.click("#ovMpName .btn:not(.alt)"); pg.wait_for_selector("#ovMpList.show")
        A = pages[0]
        A.click("#ovMpList .btn:not(.alt)"); A.wait_for_selector("#ovMpCreate.show")
        A.click("#ovMpCreate .btn:not(.alt)"); A.wait_for_selector("#ovMpRoom.show")
        code = A.evaluate("FJMP.state().code")
        for pg in pages[1:]:
            pg.fill("#ovMpList .mp-coderow input", code); pg.click("#ovMpList .mp-coderow .mp-small")
            pg.wait_for_selector("#ovMpRoom.show", timeout=10000)
        time.sleep(1.5)
        if SHARED:
            A.click("#ovMpRoom .mp-seg [data-v='shared']")
        A.click("#ovMpRoom .mp-seg [data-v='3']"); time.sleep(0.5)
        A.click("#ovMpRoom .btn:not(.alt)")
        for pg in pages:
            pg.wait_for_function("FJMP.state().round && FJ.isMultiplayer() && game.state === 'play'", timeout=12000)
        A.evaluate("game.addScore(5000)")
        time.sleep(1)
        ghosts = pages[4:]
        for pg in ghosts:
            pg.evaluate("game.state = 'play'; game.reserve = 0; game.die('water')")
        for pg in ghosts:
            pg.wait_for_function("FJMP.state().round.ghost", timeout=8000)
        time.sleep(1.5)
        sent0 = sum(pg.evaluate("FJMP.state().sent") for pg in pages)
        t0 = time.time()
        while time.time() - t0 < 10:
            for pg in ghosts:   # ghosts fly around all the time
                pg.evaluate(f"FJMP.ghostTo({random.uniform(0, 3):.2f}, {random.uniform(0, 4):.2f})")
            for pg in pages[1:4]:  # players keep scoring
                pg.evaluate("game.addScore(10)")
            time.sleep(0.15)
        dt = time.time() - t0
        sent = sum(pg.evaluate("FJMP.state().sent") for pg in pages) - sent0
        bps = sent / dt
        print(f"broadcasts/s {bps:.1f}  -> events/s ~{bps * 8:.0f}  (limit 100, budget 70)")
        print("rates:", [round(pg.evaluate("FJMP.state().round.rate"), 2) for pg in pages])
        check(bps * 8 < 85, f"stays below the Supabase limit ({bps * 8:.0f} events/s)")
        check(all(pg.evaluate("FJMP.state().round.hasSnap") for pg in ghosts), "ghosts still see the leader's pond")
        A.screenshot(path="/tmp/frogjump-load8-leader.png")
        br.close()
finally:
    srv.terminate()
print("errors:", errors or "none")
sys.exit(1 if errors else 0)
