#!/usr/bin/env python3
"""Shared ponds with 3 players (local transport, 3 tabs).

Checks: host setting, exactly one pond owner per level, followers see the owner's pond and
each other, a follower's bonus pickup reaches the owner, respawn stays on the shared pond,
owner leaves -> a follower takes over, newcomer on a level becomes follower, ghosts get the
leader's pond, buzz cooldown shrinks a little with the number of ghosts, no JS errors.

    python3 tools/test/mp/shared.py
"""
import os
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
PORT = 8766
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


SIZES = "0123456789ABCDEFGHIJ"


def similarity(a, b):
    """Share of cells that agree; the two snapshots are taken a moment apart, so a lily may be
    one size step further or just turning from sinking (r) to gone (.)."""
    if not a or not b or len(a) != len(b):
        return 0

    def rank(ch):
        return SIZES.index(ch) if ch in SIZES else 20 if ch == "r" else 21

    return sum(1 for x, y in zip(a, b) if abs(rank(x) - rank(y)) <= 1) / len(a)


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
        A.click("#ovMpRoom .mp-seg [data-v='shared']")
        A.click("#ovMpRoom .mp-seg [data-v='normal']")
        check(wait(lambda: B.evaluate("FJMP.state().settings.ponds") == "shared"), "setting 'Gemeinsam' reaches the others")
        check("selben Teich" in B.inner_text("#ovMpRoom"), "hint explains shared ponds")
        A.screenshot(path="/tmp/frogjump-shared-room.png")
        A.click("#ovMpRoom .btn:not(.alt)")
        for pg in pages:
            pg.wait_for_function("FJMP.state().round && FJ.isMultiplayer()", timeout=8000)

        # exactly one owner on level 1
        def roles():
            return [pg.evaluate("FJ.role()") for pg in pages]
        check(wait(lambda: roles().count("owner") == 1 and roles().count("follower") == 2, 6), f"one owner, two followers {roles()}")
        owner = pages[roles().index("owner")]
        followers = [pg for pg in pages if pg is not owner]
        F1, F2 = followers
        for pg in pages:
            pg.wait_for_function("game.state === 'play'", timeout=8000)
        time.sleep(0.8)
        so, sf = owner.evaluate("FJ.snapshot()"), F1.evaluate("FJ.snapshot()")
        sim = similarity(so["cells"], sf["cells"])
        check(sim > 0.85, f"follower sees the owner's pond ({sim:.0%} equal)")
        check(so["star"] == sf["star"], "same star")
        check(wait(lambda: all(rnd(pg)["peers"] == 2 for pg in pages)), "everybody sees the two other frogs")
        F1.screenshot(path="/tmp/frogjump-shared-follower.png")

        # follower takes a blue bonus -> gone on the owner's pond too
        x, y = 1, owner.evaluate("pond.rows - 1")
        owner.evaluate(f"(() => {{ const c = pond.f[{x}][{y}]; c.s = 0; c.decay = 1; c.bonus = BONUS.SMALL; }})()")
        check(wait(lambda: F1.evaluate(f"pond.f[{x}][{y}].bonus") == 1, 3), "bonus arrives on the follower")
        before = F1.evaluate("game.score")
        F1.evaluate(f"(() => {{ pond.fx = {x}; pond.fy = {y}; }})()")
        check(wait(lambda: owner.evaluate(f"pond.f[{x}][{y}].bonus") == 0, 3), "owner removed the bonus the follower took")
        check(F1.evaluate("game.score") > before, "follower got the points")

        # respawn of a follower stays on the shared pond
        F1.evaluate("game.die('water')")
        F1.wait_for_function("game.state === 'play'", timeout=8000)
        check(F1.evaluate("FJ.role()") == "follower", "after a lost life still follower")
        time.sleep(0.6)
        sim = similarity(owner.evaluate("FJ.snapshot()")["cells"], F1.evaluate("FJ.snapshot()")["cells"])
        check(sim > 0.85, f"respawned on the same pond ({sim:.0%} equal)")

        # owner reaches the star -> level 2; one of the followers takes over level 1
        owner.evaluate("(() => { pond.fx = pond.ex; pond.fy = pond.ey; })()")
        owner.wait_for_function("game.level === 1 && game.state === 'play'", timeout=8000)
        check(owner.evaluate("FJ.role()") == "owner", "owner alone on level 2 owns it")
        check(wait(lambda: sorted([F1.evaluate("FJ.role()"), F2.evaluate("FJ.role()")]) == ["follower", "owner"], 5),
              "a follower took over level 1")
        new_owner = F1 if F1.evaluate("FJ.role()") == "owner" else F2
        rest = F2 if new_owner is F1 else F1
        time.sleep(0.8)
        sim = similarity(new_owner.evaluate("FJ.snapshot()")["cells"], rest.evaluate("FJ.snapshot()")["cells"])
        check(sim > 0.8, f"level 1 keeps running after the handover ({sim:.0%} equal)")

        # newcomer on level 2 becomes follower of the first one there
        rest.evaluate("(() => { pond.fx = pond.ex; pond.fy = pond.ey; })()")
        rest.wait_for_function("game.level === 1 && game.state === 'play'", timeout=10000)
        check(rest.evaluate("FJ.role()") == "follower", "newcomer on level 2 is follower")
        check(wait(lambda: rnd(rest)["peers"] >= 1), "newcomer sees the frog already on level 2")
        rest.screenshot(path="/tmp/frogjump-shared-level2.png")

        # two ghosts: they watch the leader's pond, buzz cooldown shrinks a little (normal 5 s -> 4.75 s with 2 ghosts)
        for pg in (new_owner, rest):
            pg.evaluate("game.state = 'play'; game.reserve = 0; game.die('water')")
        for pg in (new_owner, rest):
            pg.wait_for_function("FJMP.state().round.ghost", timeout=6000)
        check(wait(lambda: len(rnd(owner)["activeGhosts"]) == 2), "two active ghosts")
        check(wait(lambda: rnd(rest)["hasSnap"], 5), "ghost gets the leader's pond")
        owner.evaluate("game.state = 'play'")
        fx, fy = owner.evaluate("[pond.fx, pond.fy]")
        rest.evaluate(f"FJMP.ghostTo({fx}, {fy} - 1)")
        check(wait(lambda: not rest.is_disabled(".dpad .mp-gb-buzz"), 3), "buzz enabled next to the leader")
        rest.click(".dpad .mp-gb-buzz")
        check(wait(lambda: 4000 < rnd(rest)["buzzLeft"] <= 4800, 3), f"buzz cooldown shrinks a little with 2 ghosts (4.75 s) ({rnd(rest)['buzzLeft']:.0f} ms)")
        check(owner.evaluate("game.buzzUntil > Date.now() - 3000"), "leader was buzzed")
        rest.screenshot(path="/tmp/frogjump-shared-ghost.png")
        br.close()
finally:
    srv.terminate()
print("errors:", errors if errors else "none")
sys.exit(1 if errors else 0)
