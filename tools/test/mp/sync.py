#!/usr/bin/env python3
"""Together mode (settings.ponds = "sync") with 3 players (local transport, 3 tabs).

Checks: host setting and hint, one shared pond, the first one at the star waits at the start of
level 2 (pond frozen, no input, "waiting for ..." note with the names, watches level 1 as a
spectator, hourglass in the mini ranking, does not lead), the next level starts only when all
have cleared level 1, a player who is out (ghost) is not waited for, no JS errors.

    python3 tools/test/mp/sync.py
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


def rnd(pg):
    return pg.evaluate("FJMP.state().round")


def wait(cond, timeout=8.0, step=0.1):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if cond():
                return True
        except Exception:
            pass
        time.sleep(step)
    return False


def to_star(pg):
    pg.evaluate("(() => { game.state = 'play'; hideBanner(); pond.fx = pond.ex; pond.fy = pond.ey; })()")


try:
    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        pages = []
        for i in range(3):
            pg = ctx.new_page()
            pg.on("pageerror", lambda e, i=i: errors.append(f"p{i} pageerror {e}"))
            pg.on("console", lambda m, i=i: m.type == "error" and errors.append(f"p{i} console {m.text}"))
            pg.goto(f"http://localhost:{PORT}/index.html?mp=local")
            pages.append(pg)
        A, B, C = pages
        for pg, n in zip(pages, ["Anna", "Ben", "Chris"]):
            pg.evaluate("localStorage.removeItem('frogjump.name'); localStorage.removeItem('frogjump.mpname')"); pg.click("#bMp")  # tabs share storage: each one is a new device; pg.wait_for_selector("#ovMpName.show")
            pg.fill("#mpName", n); pg.click("#ovMpName .btn:not(.alt)")
            pg.wait_for_selector("#ovMpList.show")
        A.click("#ovMpList .btn:not(.alt)"); A.wait_for_selector("#ovMpCreate.show")
        A.click("#ovMpCreate .btn:not(.alt)"); A.wait_for_selector("#ovMpRoom.show")
        code = A.evaluate("FJMP.state().code")
        for pg in (B, C):
            pg.fill("#ovMpList .mp-coderow input", code)
            pg.click("#ovMpList .mp-coderow .mp-small")
            pg.wait_for_selector("#ovMpRoom.show", timeout=8000)
        time.sleep(1.2)
        A.click("#ovMpRoom .mp-seg [data-v='sync']")
        check(wait(lambda: B.evaluate("FJMP.state().settings.ponds") == "sync"), "setting 'Zusammen' reaches the others")
        check("bis alle das Level geschafft" in B.inner_text("#ovMpRoom"), "hint explains the together mode")
        check(B.is_visible("#ovMpRoom .mp-lookbox") and "andere frösche" in B.inner_text("#ovMpRoom").lower(), "own setting 'Andere Frösche' in the waiting room")
        A.screenshot(path="/tmp/frogjump-sync-room.png")
        A.click("#ovMpRoom .btn:not(.alt)")
        for pg in pages:
            pg.wait_for_function("FJMP.state().round && FJ.isMultiplayer()", timeout=8000)
        for pg in pages:
            pg.wait_for_function("game.state === 'play' || game.state === 'banner'", timeout=8000)

        def roles():
            return [pg.evaluate("FJ.role()") for pg in pages]
        check(wait(lambda: roles().count("owner") == 1 and roles().count("follower") == 2, 6), f"one shared pond: one owner, two followers {roles()}")
        check(wait(lambda: all(rnd(pg)["peers"] == 2 for pg in pages)), "everybody sees the two other frogs")

        # other frogs' visibility: own choice, 👁 in the bar cycles it, stored per device
        for pg in pages:
            pg.wait_for_function("game.state === 'play' || (game.state === 'banner' && !document.querySelector('#mpCountdown.show'))", timeout=8000)
        time.sleep(0.8)
        check(A.evaluate("FJ.peerLook()") == "light", "other frogs are see-through by default")
        check(A.is_visible("#mpBar .mp-look"), "👁 button in the round bar")
        A.click("#mpBar .mp-look")
        check(A.evaluate("FJ.peerLook()") == "faint" and A.evaluate("localStorage.getItem('frogjump.peerLook')") is not None, "👁 switches to 'Kaum sichtbar' and is stored")
        check(A.is_visible(".mp-look-toast"), "short note says the new setting")
        A.screenshot(path="/tmp/frogjump-sync-faint.png")
        A.click("#mpBar .mp-look")
        check(A.evaluate("FJ.peerLook()") == "full", "👁 cycles on to 'Normal'")
        A.screenshot(path="/tmp/frogjump-sync-normal.png")
        A.click("#mpBar .mp-look")

        # Anna reaches the star -> waits at the start of level 2
        to_star(A)
        A.wait_for_function("game.level === 1 && game.state === 'banner'", timeout=6000)
        check(A.evaluate("FJ.waiting()") == 2, "Anna waits at the start of level 2")
        time.sleep(2.5)
        check(A.evaluate("game.state") == "banner", "level 2 does not start on its own")
        A.evaluate("press('up')")
        check(A.evaluate("game.state === 'banner' && game.queue.length === 0"), "no hopping while waiting")
        check(wait(lambda: A.is_visible(".mp-wait-note")), "waiting note is shown")
        note = A.inner_text(".mp-wait-note")
        check("Ben" in note and "Chris" in note, f"note names who still plays ({note})")
        check(wait(lambda: rnd(A)["watching"], 5), "Anna watches level 1 meanwhile")
        check(wait(lambda: "⏳" in B.inner_text("#mpBar .mp-rank")), "hourglass for the waiting player in the ranking")
        a_id = A.evaluate("Object.keys(FJMP.state().round.prog).find(id => FJMP.state().round.prog[id].wait)")
        check(a_id is not None and rnd(B)["leader"] != a_id, "a waiting player does not lead")
        A.screenshot(path="/tmp/frogjump-sync-waiting.png")

        # Ben clears too -> still waiting for Chris
        to_star(B)
        B.wait_for_function("game.level === 1 && game.state === 'banner'", timeout=6000)
        time.sleep(1.5)
        check(A.evaluate("FJ.waiting()") == 2 and B.evaluate("FJ.waiting()") == 2, "both wait while Chris still plays")
        check(wait(lambda: A.inner_text(".mp-wait-note").count(",") == 0 and "Chris" in A.inner_text(".mp-wait-note")), "note now only names Chris")

        # Chris clears -> everybody starts level 2 together
        to_star(C)
        for pg in pages:
            pg.wait_for_function("game.level === 1 && game.state === 'play'", timeout=10000)
        check(all(pg.evaluate("FJ.waiting()") == 0 for pg in pages), "level 2 started for all three")
        check(not A.is_visible(".mp-wait-note"), "waiting note gone")
        check(not rnd(A)["watching"], "spectator view closed")
        check(wait(lambda: roles().count("owner") == 1, 6), f"level 2: one owner {roles()}")
        check(wait(lambda: all(rnd(pg)["peers"] == 2 for pg in pages)), "everybody on the same level-2 pond")

        # Anna clears level 2; Ben loses his last life -> Anna only waits for Chris
        to_star(A)
        A.wait_for_function("game.level === 2 && game.state === 'banner'", timeout=6000)
        B.evaluate("game.state = 'play'; game.reserve = 0; game.die('water')")
        B.wait_for_function("FJMP.state().round.ghost", timeout=6000)
        check(wait(lambda: "Ben" not in A.inner_text(".mp-wait-note")), "a ghost is not waited for")
        to_star(C)
        for pg in (A, C):
            pg.wait_for_function("game.level === 2 && game.state === 'play'", timeout=10000)
        check(True, "level 3 starts once the remaining player cleared")
        br.close()
finally:
    srv.terminate()
print("errors:", errors if errors else "none")
sys.exit(1 if errors else 0)
