#!/usr/bin/env python3
"""Multiplayer rating (Elo) end to end with 3 players (local transport, fake Supabase via interception).

Checks: opt-in checkbox, round id from the host, every player submits its own order, the end
screen shows the new rating with +/- and new badges, the Bestenliste tab "Elo" shows season,
own tier and the list; no JS errors.

    python3 tools/test/mp/rating.py
"""
import json, os, subprocess, sys, time
from playwright.sync_api import sync_playwright

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
PORT = 8769
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "-d", REPO], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.8)
errors, subs, finals = [], {}, {}


def check(c, m):
    print(("OK   " if c else "FAIL ") + m)
    if not c:
        errors.append(m)


def fake(route, request):
    fn = request.url.rsplit("/", 1)[-1]
    b = json.loads(request.post_data or "{}")
    if fn == "fj_mp_submit":
        subs.setdefault(b["p_rid"], {})[b["p_device"] + b["p_sid"]] = b
        res = {"ok": True}
    elif fn == "fj_mp_finalize":
        ss = list(subs.get(b["p_rid"], {}).values())
        orders = {}
        for x in ss:
            orders.setdefault(json.dumps(x["p_order"]), []).append(x)
        best = max(orders.values(), key=len) if orders else []
        if len(best) < 2:
            res = {"done": False}
        else:
            order = best[0]["p_order"]
            results = [{"sid": x["p_sid"], "name": x["p_name"], "place": order.index(x["p_sid"]) + 1,
                        "before": 1000, "after": 1000 + (16 if order.index(x["p_sid"]) == 0 else -8),
                        "delta": 16 if order.index(x["p_sid"]) == 0 else -8, "rounds": 1} for x in best]
            win = next(x["p_sid"] for x in best if order.index(x["p_sid"]) == 0)
            res = {"done": True, "results": results, "badges": [{"sid": win, "badge": "first_win"}]}
            finals[b["p_rid"]] = res
    elif fn == "fj_mp_leaderboard":
        res = {"season": "2026-12", "rows": [{"rank": 1, "name": "Profi", "rating": 1210, "rounds": 12, "wins": 7, "me": False, "badges": 3}],
               "mine": {"rating": 1016, "rounds": 1, "wins": 1, "best": 1016, "rank": 2},
               "champion": {"name": "Oma", "rating": 1302}}
    elif fn == "fj_mp_profile":
        res = {"badges": [{"badge": "first_win", "season": ""}]}
    else:
        res = {"rows": [], "mine": None}
    route.fulfill(status=200, content_type="application/json", body=json.dumps(res), headers={"Access-Control-Allow-Origin": "*"})


try:
    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        ctx.route("**/rest/v1/rpc/*", fake)
        pages = []
        for i in range(3):
            pg = ctx.new_page()
            pg.on("pageerror", lambda e, i=i: errors.append(f"p{i} {e}"))
            pg.goto(f"http://localhost:{PORT}/index.html?mp=local")
            pages.append(pg)
        A, B, C = pages
        for pg, n in zip(pages, ["Anna", "Ben", "Chris"]):
            pg.evaluate("localStorage.removeItem('frogjump.name'); localStorage.removeItem('frogjump.mpname')"); pg.click("#bMp")  # tabs share storage: each one is a new device; pg.wait_for_selector("#ovMpName.show")
            pg.fill("#mpName", n); pg.click("#ovMpName .btn:not(.alt)"); pg.wait_for_selector("#ovMpList.show")
        A.click("#ovMpList .btn:not(.alt)"); A.wait_for_selector("#ovMpCreate.show")
        A.click("#ovMpCreate .btn:not(.alt)"); A.wait_for_selector("#ovMpRoom.show")
        code = A.evaluate("FJMP.state().code")
        for pg in (B, C):
            pg.fill("#ovMpList .mp-coderow input", code); pg.click("#ovMpList .mp-coderow .mp-small")
            pg.wait_for_selector("#ovMpRoom.show", timeout=8000)
        time.sleep(1)
        check(A.is_visible(".mp-rated"), "opt-in checkbox in the waiting room")
        for pg in pages:
            if not pg.is_checked(".mp-rated input"):
                pg.check(".mp-rated input")
        A.screenshot(path="/tmp/frogjump-rating-room.png")
        A.click("#ovMpRoom .mp-seg [data-v='1']"); time.sleep(0.4)
        A.click("#ovMpRoom .btn:not(.alt)")
        for pg in pages:
            pg.wait_for_function("FJMP.state().round && FJ.isMultiplayer() && game.state === 'play'", timeout=9000)
        # fake a long round (the server needs >= 30 s), B leads
        for pg in pages:
            pg.evaluate("(() => { const s = FJMP.state(); })()")
        B.evaluate("game.addScore(3000)"); time.sleep(0.8)
        for pg in (A, C, B):
            pg.evaluate("game.state = 'play'; game.reserve = 0; game.die('water')")
            time.sleep(0.4)
        for pg in pages:
            pg.wait_for_selector("#ovMpEnd.show", timeout=10000)
        time.sleep(0.5)
        check(len(subs) == 1 and len(next(iter(subs.values()))) == 3, f"every player submitted ({sum(len(v) for v in subs.values())})")
        orders = {json.dumps(x["p_order"]) for x in next(iter(subs.values())).values()}
        check(len(orders) == 1, "all reported the same order")
        for pg in pages:
            pg.wait_for_function("document.querySelector('#ovMpEnd .mp-badges').textContent.includes('Deine Wertung')", timeout=15000)
        txt = B.inner_text("#ovMpEnd")
        check("+16" in txt and "Erster Sieg" in txt, "winner sees +16 and the new badge")
        check("-8" in A.inner_text("#ovMpEnd"), "others see their minus")
        B.screenshot(path="/tmp/frogjump-rating-end.png")
        # Bestenliste -> Elo tab (leave the room first)
        A.click("#ovMpEnd .btn.alt"); A.wait_for_selector("#ovMenu.show", timeout=6000)
        A.click("#bScores"); A.click("#hsTabs button[data-p=elo]")
        A.wait_for_function("document.querySelector('#hsMe').textContent.includes('1016')", timeout=6000)
        t = A.inner_text("#ovScores")
        check("Saison Dezember 2026" in t and "Profi" in t and "Oma" in t, "Elo tab: season, list, last champion")
        check("Erster Sieg" in t and "4 Runden" in t, "own card: badges and rounds until placed")
        A.screenshot(path="/tmp/frogjump-rating-board.png")
        br.close()
finally:
    srv.terminate()
print("errors:", errors or "none")
sys.exit(1 if errors else 0)
