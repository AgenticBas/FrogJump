#!/usr/bin/env python3
"""Ghost controls on a PC (no touch): big action bar below the pond with key hints,
Space buzzes when close to the leader, E eats. 2 players, local transport.

    python3 tools/test/mp/ghost_pc.py
"""
import os
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
PORT = 8767
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "-d", REPO],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.8)
errors = []


def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        errors.append(msg)


try:
    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(viewport={"width": 1280, "height": 800})
        A, B = ctx.new_page(), ctx.new_page()
        for i, pg in enumerate((A, B)):
            pg.on("pageerror", lambda e, i=i: errors.append(f"p{i} {e}"))
            pg.goto(f"http://localhost:{PORT}/index.html?mp=local")
        for pg, n in ((A, "Anna"), (B, "Ben")):
            pg.evaluate("localStorage.removeItem('frogjump.name'); localStorage.removeItem('frogjump.mpname')"); pg.click("#bMp")  # tabs share storage: each one is a new device; pg.wait_for_selector("#ovMpName.show")
            pg.fill("#mpName", n); pg.click("#ovMpName .btn:not(.alt)"); pg.wait_for_selector("#ovMpList.show")
        A.click("#ovMpList .btn:not(.alt)"); A.wait_for_selector("#ovMpCreate.show")
        A.click("#ovMpCreate .btn:not(.alt)"); A.wait_for_selector("#ovMpRoom.show")
        code = A.evaluate("FJMP.state().code")
        B.fill("#ovMpList .mp-coderow input", code); B.click("#ovMpList .mp-coderow .mp-small")
        B.wait_for_selector("#ovMpRoom.show", timeout=8000)
        time.sleep(1)
        A.click("#ovMpRoom .mp-seg [data-v='1']"); A.click("#ovMpRoom .mp-seg [data-v='normal']")
        time.sleep(0.5)
        A.click("#ovMpRoom .btn:not(.alt)")
        for pg in (A, B):
            pg.wait_for_function("FJMP.state().round && FJ.isMultiplayer()", timeout=8000)
            pg.wait_for_function("game.state === 'play'", timeout=8000)
        A.evaluate("game.score = 500; game.addScore && game.addScore(0)")
        B.evaluate("game.die('water')")
        B.wait_for_function("FJMP.state().round.ghost", timeout=6000)
        time.sleep(0.6)
        check(B.is_visible(".mp-gkeys"), "PC: action bar below the pond")
        check(not B.is_visible("#mpBar .mp-gb"), "no small buttons in the top bar")
        check(not B.is_visible(".dpad"), "no d-pad on the PC")
        txt = B.inner_text(".mp-gkeys")
        check("Leertaste" in txt and "blaue Punkte" in txt, f"key on the button, eating explained ({txt!r})")
        check("Pfeiltasten" in B.inner_text(".mp-ghint"), "hint with the arrow keys next to the buttons")
        check(B.is_visible("#mpBar .mp-exit .lbl"), "exit button says Verlassen")
        fx, fy = A.evaluate("[pond.fx, pond.fy]")
        B.evaluate(f"FJMP.ghostTo({fx} + 4, {fy})")
        time.sleep(0.4)
        check(B.is_disabled(".mp-gk-buzz") and "Näher" in B.inner_text(".mp-gk-buzz"), "far away: 'Näher ran'")
        B.evaluate(f"FJMP.ghostTo({fx} + 1, {fy})")
        time.sleep(0.5)
        check(not B.is_disabled(".mp-gk-buzz"), "close: Erschrecken ready")
        B.screenshot(path="/tmp/frogjump-ghost-pc.png")
        A.evaluate("game.state = 'play'")
        B.keyboard.press(" ")
        time.sleep(0.6)
        check(A.evaluate("game.buzzUntil > Date.now() - 2000"), "Space scared the leader")
        check(B.evaluate("FJMP.state().round.buzzLeft") > 3000, "cooldown running")
        br.close()
finally:
    srv.terminate()
print("errors:", errors if errors else "none")
sys.exit(1 if errors else 0)
