#!/usr/bin/env python3
"""Profile test (needs Python Playwright with Chromium).

"Mein Profil": one name for everything (migration from the old multiplayer name, profile ->
game over -> multiplayer and back), single-player achievements driven through the real game
logic (toast, stored with date, not counted in multiplayer), overlay content (achievements,
Elo card and badges from a fake Supabase), and the transfer code between two browser contexts
(separate localStorage): create, confirmation before overwriting, wrong code, redeem, merge,
single use. Supabase RPC calls are answered by a fake server via request interception.

    python3 tools/test/profile.py          (screenshots: /tmp/profile-*.png)
"""
import functools
import http.server
import json
import os
import random
import re
import socketserver
import sys
import threading
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/index.html"
ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
errors, ok = [], True
calls = []
codes = {}          # code -> {device, payload, at, used}


def check(cond, msg):
    global ok
    print(("OK   " if cond else "FAIL ") + msg)
    ok = ok and bool(cond)


def fake(route, request):
    fn = request.url.rsplit("/", 1)[-1]
    body = json.loads(request.post_data or "{}")
    calls.append((fn, body))
    if fn == "fj_mp_leaderboard":
        res = {"season": "2026-12", "rows": [], "mine": {"rank": 3, "rating": 1123, "rounds": 7, "wins": 2}, "champion": None}
    elif fn == "fj_mp_profile":
        res = {"badges": [{"badge": "first_win", "season": "2026-12"}, {"badge": "glutton", "season": "2026-11"},
                          {"badge": "glutton", "season": "2026-12"}]}
    elif fn == "fj_profile_code_create":
        c = "".join(random.choice(ALPHA) for _ in range(8))
        codes[c] = {"device": body["p_device"], "payload": body["p_payload"], "at": time.time(), "used": False}
        res = {"ok": True, "code": c[:4] + "-" + c[4:], "expires_in": 600}
    elif fn == "fj_profile_code_redeem":
        c = re.sub(r"[\s-]", "", body["p_code"].upper())
        r = codes.get(c)
        if not r or r["used"] or time.time() - r["at"] > 600:
            res = {"ok": False, "error": "not_found"}
        elif r["device"] == body["p_device"]:
            res = {"ok": False, "error": "same_device"}
        else:
            r["used"] = True
            res = {"ok": True, "device": r["device"], "payload": r["payload"]}
            r["payload"] = None
    elif fn == "fj_submit_score":       # the online opt-in is pre-ticked at game over
        res = {"ok": True, "id": len(calls)}
    elif fn == "fj_rename_player":
        res = {"ok": True, "scores": 0, "rating": 0}
    else:
        res = {}
    route.fulfill(status=200, content_type="application/json", body=json.dumps(res),
                  headers={"Access-Control-Allow-Origin": "*"})


def new_page(b, w=390, h=844, init=None):
    ctx = b.new_context(viewport={"width": w, "height": h})
    if init:
        ctx.add_init_script(init)
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.route("**/rest/v1/rpc/*", fake)
    pg.goto(URL + "?mp=local")
    pg.wait_for_load_state("load")
    return pg


def ls(pg, k):
    return pg.evaluate(f"localStorage.getItem({json.dumps(k)})")


def tick_on(pg, prep):
    """Run one game tick with the frog on its lily after `prep` (JS) set things up."""
    pg.evaluate("() => { game.state = 'play'; pond.bees = []; " + prep + "; game.tick(); }")


with sync_playwright() as p:
    b = p.chromium.launch()

    # ---------- old multiplayer name is taken over ----------
    A = new_page(b, init="if (!sessionStorage.x) { sessionStorage.x = 1; localStorage.setItem('frogjump.mpname', 'Oldie'); }")
    check(json.loads(ls(A, "frogjump.name") or "null") == "Oldie", "old multiplayer name migrated to the profile name")
    check(not [c for c in calls if c[0].startswith("fj_profile")], "nothing sent on load")

    # ---------- profile overlay ----------
    A.click("#bProfile")
    A.wait_for_selector("#ovProfile.show")
    check(A.input_value("#pfName") == "Oldie", "profile shows the name")
    n_groups = A.evaluate("new Set(ACH.map(a => a.group || a.id)).size")
    n_ach = A.evaluate("ACH.length")
    check(A.locator("#pfAch .ach > div").count() == n_groups, f"one tile per group ({n_groups} tiles, {n_ach} tiers)")
    check(A.locator("#pfAch .ach > div.off").count() == n_groups, "all locked at first")
    check(f"0 / {n_ach}" in A.text_content("#pfCount"), "counter 0 / " + str(n_ach))
    check(A.locator("#pfAch .ach-cat").count() == 6, "six chapters")
    check("0 / 10" in A.text_content("#pfAch [data-group=bugs]"), "progress shown for beetles")
    check("???" in A.text_content("#pfAch [data-id=surprise]"), "secret achievement hidden")
    A.wait_for_function("document.querySelector('#pfMpBody').textContent.includes('1123')")
    mpbox = A.text_content("#pfMpBody")
    check("Gold" in mpbox and "Platz 3" in mpbox, "Elo card with tier: " + mpbox[:60])
    check("Erster Sieg" in mpbox and "×2" in mpbox, "multiplayer badges listed")
    check(not A.is_visible("#bPfSend"), "transfer sits in the third profile tab")
    A.click("#pfTabs [data-tab=more]")
    check(A.is_visible("#bPfSend") and A.is_visible("#bPfGet"), "transfer buttons visible with Supabase")
    A.click("#pfTabs [data-tab=me]")

    # ---------- name: validation and propagation ----------
    A.fill("#pfName", "a.b"); A.click("#bPfName")
    check("Buchstaben" in A.text_content("#pfNameErr"), "invalid characters refused")
    A.fill("#pfName", "x"); A.click("#bPfName")
    check("2 Zeichen" in A.text_content("#pfNameErr"), "too short refused")
    A.fill("#pfName", "Sebastian Ä"); A.click("#bPfName")
    check("Gespeichert" in A.text_content("#pfNameOk"), "valid name saved")
    check(json.loads(ls(A, "frogjump.name")) == "Sebastian Ä" and ls(A, "frogjump.mpname") == "Sebastian Ä",
          "name stored for single player and multiplayer")
    A.click("#bPfClose")
    A.evaluate("() => { game.score = 1234; game.level = 1; game.gameOver(false); }")
    check(A.input_value("#name") == "Sebastian Ä", "game over uses the profile name")
    check(A.is_visible("#nameAs") and not A.is_visible("#name"), "game over shows the profile name instead of asking")
    A.click("#nameEdit")
    A.fill("#name", "Opa"); A.click("#bOverOk")
    A.wait_for_selector("#ovScores.show")   # the online entry (pre-ticked) is sent first
    check(json.loads(ls(A, "frogjump.name")) == "Opa" and ls(A, "frogjump.mpname") == "Opa", "game over name updates the profile")
    A.evaluate("showOverlay('ovMenu')")
    A.click("#bMp")
    A.wait_for_selector("#ovMpList.show")
    check("Opa" in A.text_content("#ovMpList .mp-hello"), "multiplayer skips the name step with a profile name")
    A.click("#ovMpList .mp-rename")
    A.wait_for_selector("#ovMpName.show")
    check(A.input_value("#mpName") == "Opa", "multiplayer uses the profile name")
    A.fill("#mpName", "M.i.a"); A.click("#ovMpName .btn:not(.alt)")
    check(A.is_visible("#mpNameErr") and "Buchstaben" in A.text_content("#mpNameErr"), "multiplayer refuses invalid names")
    A.fill("#mpName", "Mia"); A.click("#ovMpName .btn:not(.alt)")
    A.wait_for_selector("#ovMpList.show")
    check(json.loads(ls(A, "frogjump.name")) == "Mia", "multiplayer name updates the profile")
    A.click("#ovMpList .btn.alt >> text=Zurück")
    A.wait_for_selector("#ovMenu.show")

    # ---------- achievements through the game logic ----------
    A.evaluate("() => { game.newGame(); }")
    tick_on(A, "pond.fx = pond.ex; pond.fy = pond.ey")                       # level 1 cleared, no life lost
    check(A.evaluate("!!ach.got.clean1"), "level without losing a life")
    A.wait_for_selector("#toast.show")
    check("Erfolg freigeschaltet" in A.text_content("#toast") and "Ohne Kratzer" in A.text_content("#toast"), "toast shown: " + A.text_content("#toast"))
    # three blue points, then the star with no blue point left
    A.evaluate("() => { game.level = 4; game.startLevel(); game.state = 'play'; }")
    for x in range(3):
        tick_on(A, f"const c = pond.f[pond.fx][pond.fy]; c.s = pond.fresh(); c.bonus = BONUS.SMALL")
    A.evaluate("() => { for (const col of pond.f) for (const c of col) if (c.bonus === BONUS.SMALL) c.bonus = 0; }")
    tick_on(A, "pond.fx = pond.ex; pond.fy = pond.ey")
    got = A.evaluate("Object.keys(ach.got)")
    check("lvl5" in got and "allblue" in got, "level 5 and all blue points: " + str(got))
    check("clean3" not in got, "only two clean levels so far")
    A.evaluate("() => { game.level = 5; game.startLevel(); }")
    tick_on(A, "pond.fx = pond.ex; pond.fy = pond.ey")
    check(A.evaluate("!!ach.got.clean3"), "three clean levels in a row")
    # a lost life breaks the streak
    A.evaluate("() => { game.level = 6; game.startLevel(); game.state = 'play'; game.die('water'); }")
    check(A.evaluate("ach.streak === 0 && !ach.clean"), "losing a life resets the streak")
    # jumps, beetles, points, surprise
    A.evaluate("() => { game.level = 6; game.startLevel(); ach.stats.jumps = 999; ach.stats.bugs = 9; }")
    tick_on(A, "pond.fx = 0; pond.fy = pond.rows - 1; for (const c of [pond.f[1][pond.rows - 1]]) c.s = pond.fresh(); game.queue = ['right']")
    check(A.evaluate("!!ach.got.jumps1000 && ach.stats.jumps === 1000"), "1000 jumps")
    tick_on(A, "pond.addBug(); const g = pond.bugs[pond.bugs.length - 1]; g.x = pond.fx; g.y = pond.fy; g.alive = true")
    check(A.evaluate("!!ach.got.bugs10"), "10 beetles")
    A.evaluate("() => game.addScore(50000)")
    check(A.evaluate("!!ach.got.score50k"), "50.000 points in one game")
    tick_on(A, "pond.ra = () => 0; const c = pond.f[pond.fx][pond.fy]; c.s = pond.fresh(); c.bonus = BONUS.ADV")
    check(A.evaluate("!!ach.got.surprise"), "secret surprise achievement")
    A.evaluate("() => { mode = 'fixed'; game.level = 9; game.startLevel(); }")
    tick_on(A, "pond.fx = pond.ex; pond.fy = pond.ey")
    got = A.evaluate("Object.keys(ach.got)")
    check("classic10" in got and "lvl10" in got, "classic level 10")
    check(json.loads(ls(A, "frogjump.stats"))["jumps"] >= 1000, "stats stored")
    # multiplayer does not count
    j = A.evaluate("ach.stats.jumps")
    A.evaluate("() => { mp.active = true; ach.jump(); ach.bug(); ach.cleared(25); mp.active = false; }")
    check(A.evaluate(f"ach.stats.jumps === {j} && !ach.got.win"), "nothing counted in multiplayer")
    A.evaluate("() => { game.state = 'menu'; mode = 'grow'; showOverlay('ovMenu'); }")

    # stored with date, shown after a reload
    A.reload(); A.wait_for_load_state("load")
    A.click("#bProfile")
    earned = A.evaluate("ACH.filter(a => ach.got[a.id]).length")
    tiles = A.evaluate("new Set(ACH.filter(a => ach.got[a.id]).map(a => a.group || a.id)).size")
    check(earned >= 10 and A.locator("#pfAch .ach > div.on").count() == tiles, f"{earned} achievements earned after reload, {tiles} tiles on")
    lvl = A.text_content("#pfAch [data-group=lvl]")
    check("Silber" in lvl and "10 / 15" in lvl, "level tile: silver tier, progress to gold: " + lvl)
    check("Gold" not in A.text_content("#pfAch [data-group=bugs]") and "10 / 50" in A.text_content("#pfAch [data-group=bugs]"), "beetles: bronze, progress to silver")
    check("✓" in A.text_content("#pfAch [data-id=surprise]") and "Überraschung" in A.text_content("#pfAch [data-id=surprise]"),
          "secret achievement revealed with date")
    A.wait_for_function("document.querySelector('#pfMpBody').textContent.includes('1123')")
    A.screenshot(path="/tmp/profile-mobile.png", full_page=True)
    A.locator("#ovProfile .card").evaluate("c => c.scrollTop = c.scrollHeight")
    A.screenshot(path="/tmp/profile-mobile-bottom.png")


    # ---------- tiers, secrets, game over, menu goal ----------
    A.click("#bPfClose")
    A.evaluate("() => { game.newGame(); }")
    A.evaluate("() => { ach.stats.bugs = 49; }")
    tick_on(A, "pond.addBug(); const g = pond.bugs[pond.bugs.length - 1]; g.x = pond.fx; g.y = pond.fy; g.alive = true")
    check(A.evaluate("!!ach.got.bugs50"), "beetles silver tier at 50")
    A.wait_for_function("document.querySelector('#toast').textContent.includes('Käferjäger · Silber')")
    check(True, "toast with tier: " + A.text_content("#toast"))
    # patient: 15 s without hopping
    A.evaluate("() => { game.level = 1; game.startLevel(); game.state = 'play'; pond.bees = []; ach.stillTicks = 899; }")
    tick_on(A, "const c = pond.f[pond.fx][pond.fy]; c.s = pond.fresh()")
    check(A.evaluate("!!ach.got.patient"), "secret: 15 s on one lily")
    # bee whisperer: land next to a bee, survive 1 s
    A.evaluate("""() => { game.level = 3; game.startLevel(); game.state = 'play'; pond.bees = [];
      pond.fx = 1; pond.fy = 1; for (const col of pond.f) for (const c of col) c.s = pond.fresh();
      pond.addBee(); const b = pond.bees[pond.bees.length - 1]; b.x = 3; b.y = 1; b.alive = true; pond.moveBee = () => {};
      game.queue = ['right']; game.tick(); for (let i = 0; i < 61; i++) { pond.fx = 2; pond.fy = 1; game.state = 'play'; ach.tick(); } }""")
    check(A.evaluate("!!ach.got.beeclose"), "secret: next to a bee and survived")
    # unlucky: three lives lost in level 1
    A.evaluate("() => { ach.stats.l1deaths = 0; for (let i = 0; i < 3; i++) { game.level = 0; game.startLevel(true); game.state = 'play'; game.die('water'); } }")
    check(A.evaluate("!!ach.got.unlucky"), "secret: three times in level 1")
    # nostalgia: classic level 1-7 clean, fast level, night owl
    A.evaluate("() => { mode = 'fixed'; game.newGame(); }")
    for lv in range(7):
        A.evaluate(f"() => {{ game.level = {lv}; game.startLevel(); }}")
        tick_on(A, "pond.fx = pond.ex; pond.fy = pond.ey")
    got = A.evaluate("Object.keys(ach.got)")
    check("nostalgia" in got and "classic5" in got and "clean5" in got and "fast" in got, "classic 1-7 clean, tiers, fast level: " + str(got))
    A.evaluate("() => { const H = Date.prototype.getHours; Date.prototype.getHours = () => 2; game.level = 7; game.startLevel(); game.state = 'play'; pond.bees = []; pond.fx = pond.ex; pond.fy = pond.ey; game.tick(); Date.prototype.getHours = H; }")
    check(A.evaluate("!!ach.got.night"), "secret: night owl")
    A.evaluate("() => { game.score = 4000; game.gameOver(false); }")
    over = A.text_content("#overAch")
    check("Neu freigeschaltet" in over and "Wie damals" in over and "Fast geschafft" in over, "game over: new achievements and next goal: " + over[:120])
    A.wait_for_timeout(1500)
    A.screenshot(path="/tmp/profile-gameover.png")
    A.click("#bOverOk")
    A.wait_for_selector("#ovScores.show")
    A.evaluate("() => { mode = 'grow'; showOverlay('ovMenu'); }")
    check(A.is_visible("#menuGoal") and "Nächstes Ziel" in A.text_content("#menuGoal"), "menu: next goal: " + A.text_content("#menuGoal"))
    A.screenshot(path="/tmp/profile-menu-goal.png")
    A.click("#menuGoal"); A.wait_for_selector("#ovProfile.show")
    A.wait_for_timeout(300)
    A.screenshot(path="/tmp/profile-album.png", full_page=True)
    A.locator("#ovProfile .card").evaluate("c => c.scrollTop = 0"); A.wait_for_timeout(3500)
    A.screenshot(path="/tmp/profile-album-top.png")


    # ---------- stage 2: rank, title, badge, multiplayer round ----------
    r0 = A.evaluate("ach.rank()")
    check(r0["pts"] > 0 and r0["name"], f"frog rank: {r0['icon']} {r0['name']} {r0['pts']} points")
    check(r0["name"] in A.text_content("#pfRankName") and "Teichpunkte" in A.text_content("#pfRankPts"), "rank shown in the profile")
    opts = A.evaluate("[...document.querySelectorAll('#pfTitle option')].map(o => o.value)")
    check("" in opts and "bugs" in opts and "mprounds" not in opts, "titles: only earned groups: " + str(opts))
    A.evaluate("pfTab('me')")
    A.select_option("#pfTitle", "bugs")
    check(json.loads(ls(A, "frogjump.title")) == "bugs" and A.evaluate("ach.title()") == "Käferjäger", "title chosen and stored")
    bd = A.evaluate("FJProfile.badge()")
    check(bd["title"] == "Käferjäger" and bd["icon"] == r0["icon"], "badge for multiplayer: " + str(bd))
    check("Käferjäger" in A.text_content("#whoTitle"), "title in the menu chip")
    got = A.evaluate("() => { mp.active = true; const r = FJ.achRound({ players: 6, place: 1, host: true, ghostHits: 3, ate: 5 }); mp.active = false; return r; }")
    ts = [x["t"] for x in got]
    check("Teichparty" in ts and "Rundensieger" in ts and "Große Runde" in ts and "Gastgeber" in ts and "Geisterstunde" in ts and "Vielfraß" in ts,
          "multiplayer round unlocks: " + str(ts))
    check(not A.is_visible("#toast.show") or "Teichparty" not in A.text_content("#toast"), "no toast during multiplayer")
    check(A.evaluate("ach.stats.mpRounds === 1 && ach.stats.mpWins === 1 && ach.stats.ghostHits === 3"), "multiplayer stats counted")
    A.evaluate("() => { mp.active = true; FJ.achRound({ players: 2, place: 2, host: false, ghostHits: 0, ate: 0 }); mp.active = false; }")
    check(A.evaluate("ach.stats.mpWins === 1 && ach.stats.mpRounds === 2"), "second place is no win")
    # rank-up: push points over the next threshold
    A.evaluate("() => { const r = ach.rank(); store.set('rankSeen', r.i); for (const a of ACH) { if (ach.rank().i > r.i) break; if (!ach.got[a.id] && !a.secret) ach.unlock(a.id); } }")
    check(A.evaluate("ach.fresh.some(f => f.startsWith('rank:'))"), "rank-up recorded")
    A.wait_for_function("document.querySelector('#toast').textContent.includes('Neuer Rang') || true")
    renderp = A.evaluate("() => { renderAch(); return document.querySelector('#pfRankName').textContent; }")
    check(renderp == A.evaluate("ach.rank().name"), "profile shows the new rank " + renderp)
    A.screenshot(path="/tmp/profile-rank.png")

    # ---------- tap a tile: detail sheet ----------
    A.click("#pfTabs [data-tab=ach]")
    A.click("#pfAch [data-group=bugs]")
    A.wait_for_selector("#achDetail.show")
    det = A.text_content("#achDetail")
    check("Käferjäger" in det and "Bronze" in det and "Silber" in det and "Gold" in det and "250" in det and "Teichpunkte" in det,
          "detail: all tiers with condition and points: " + det[:100])
    check("Geschafft am" in det and "/ 250" in det, "detail: dates for earned tiers, progress for the next")
    A.wait_for_timeout(300)
    A.screenshot(path="/tmp/profile-detail.png")
    A.click("#bAdClose")
    check(not A.is_visible("#achDetail"), "detail closes")
    A.evaluate("() => { delete ach.got.lastsec; renderAch(); }")
    A.click("#pfAch [data-id=lastsec]")
    det = A.text_content("#achDetail")
    check("Geheimer Erfolg" in det and "💡" in det and "versunken" not in det, "secret: only a hint: " + det[:80])
    A.wait_for_timeout(400); A.screenshot(path="/tmp/profile-detail-secret.png")
    A.click("#achDetail", position={"x": 5, "y": 5})
    check(not A.is_visible("#achDetail"), "tap outside closes")

    # ---------- transfer: create on A ----------
    a_dev = A.evaluate("FJBoard.device()")
    A.click("#pfTabs [data-tab=more]")
    A.click("#bPfSend")
    A.wait_for_function("/^[A-Z0-9]{4}-[A-Z0-9]{4}$/.test(document.querySelector('#pfCode').textContent)")
    code = A.text_content("#pfCode")
    check("Gültig noch" in A.text_content("#pfTimer"), "countdown shown: " + A.text_content("#pfTimer"))
    sent = [c for c in calls if c[0] == "fj_profile_code_create"][-1][1]
    check(sent["p_device"] == a_dev and sent["p_payload"]["name"] == "Mia" and "surprise" in sent["p_payload"]["achievements"],
          "payload: device, name, achievements")
    check(len(json.dumps(sent["p_payload"])) < 16384, "payload small")
    A.screenshot(path="/tmp/profile-code.png")

    # own code on the same device
    A.click("#pfSendView [data-pf-back]")
    A.click("#bPfGet"); A.fill("#pfCodeIn", code); A.click("#bPfRedeem"); A.click("#bPfRedeem")
    A.wait_for_function("document.querySelector('#pfGetErr').textContent.length > 0")
    check("diesem Gerät" in A.text_content("#pfGetErr"), "own code refused")

    # ---------- transfer: redeem on B ----------
    B = new_page(b, init="if (!sessionStorage.x) { sessionStorage.x = 1; localStorage.setItem('frogjump.name', '\"Ben\"');"
                         " localStorage.setItem('frogjump.achievements', JSON.stringify({ lvl5: 1000, bugs10: 2000 }));"
                         " localStorage.setItem('frogjump.scores', JSON.stringify([{ n: 'Ben', s: 900, l: 2 }])); }")
    b_dev = B.evaluate("FJBoard.device()")
    check(b_dev != a_dev, "two devices")
    B.click("#bProfile"); B.click("#pfTabs [data-tab=more]"); B.click("#bPfGet")
    B.fill("#pfCodeIn", "abc")
    B.click("#bPfRedeem")
    check("8 Zeichen" in B.text_content("#pfGetErr"), "short code refused locally")
    n0 = len([c for c in calls if c[0] == "fj_profile_code_redeem"])
    B.fill("#pfCodeIn", "zzzz zzzz")
    check(B.input_value("#pfCodeIn") == "ZZZZ-ZZZZ", "code input formatted")
    B.click("#bPfRedeem")
    check(B.is_visible("#pfConfirm") and "wird ersetzt" in B.text_content("#pfConfirm"), "confirmation before overwriting")
    check(len([c for c in calls if c[0] == "fj_profile_code_redeem"]) == n0, "nothing sent before confirming")
    B.screenshot(path="/tmp/profile-confirm.png")
    B.click("#bPfRedeem")
    B.wait_for_function("document.querySelector('#pfGetErr').textContent.length > 0")
    check("gibt es nicht" in B.text_content("#pfGetErr"), "unknown code: clear message")
    check(B.evaluate("FJBoard.device()") == b_dev, "device unchanged after a failed attempt")
    B.fill("#pfCodeIn", code.lower().replace("-", ""))
    B.click("#bPfRedeem"); B.click("#bPfRedeem")
    B.wait_for_function("document.querySelector('#pfGetOk').textContent.length > 0")
    check("übernommen" in B.text_content("#pfGetOk") and "Mia" in B.text_content("#pfGetOk"), "success message")
    check(B.evaluate("FJBoard.device()") == a_dev and json.loads(ls(B, "frogjump.device")) == a_dev, "old device id adopted")
    check(json.loads(ls(B, "frogjump.name")) == "Mia" and ls(B, "frogjump.mpname") == "Mia", "name taken over")
    achB = json.loads(ls(B, "frogjump.achievements"))
    check(achB["lvl5"] == 1000 and achB["bugs10"] == 2000 and "surprise" in achB and "jumps1000" in achB,
          "achievements merged, earlier date kept")
    scB = json.loads(ls(B, "frogjump.scores"))
    check(any(e["n"] == "Ben" for e in scB) and any(e["n"] == "Opa" for e in scB), "best lists merged")
    B.click("#pfGetView [data-pf-back]")
    check(B.evaluate("ACH.filter(a => ach.got[a.id]).length") >= 10 and B.input_value("#pfName") == "Mia", "profile overlay shows the merged profile")
    check(B.evaluate("ach.stats.jumps") >= 1000, "statistics merged")

    # single use
    C = new_page(b)
    C.click("#bProfile"); C.click("#pfTabs [data-tab=more]"); C.click("#bPfGet"); C.fill("#pfCodeIn", code); C.click("#bPfRedeem"); C.click("#bPfRedeem")
    C.wait_for_function("document.querySelector('#pfGetErr').textContent.length > 0")
    check("gibt es nicht" in C.text_content("#pfGetErr"), "code works only once")

    # ---------- desktop screenshot ----------
    D = new_page(b, 1366, 768)
    D.evaluate("() => { ach.got = { lvl5: Date.now(), clean1: Date.now(), bugs10: Date.now() }; store.set('achievements', ach.got); }")
    D.click("#bProfile")
    D.wait_for_function("document.querySelector('#pfMpBody').textContent.includes('1123')")
    D.screenshot(path="/tmp/profile-desktop.png")
    D.click("#bPfClose")
    D.screenshot(path="/tmp/profile-menu-desktop.png")
    D.evaluate("() => { game.newGame(); }")
    D.wait_for_timeout(300)
    side = D.text_content("#sideAch")
    check(D.is_visible("#sideAch") and "Nächste Erfolge" in side and "/" in side, "desktop side panel: next achievements: " + side[:80])
    D.screenshot(path="/tmp/profile-side-desktop.png")

    # ---------- old data: new tiers unlocked silently from best lists ----------
    M = new_page(b, init="if (!sessionStorage.x) { sessionStorage.x = 1; localStorage.setItem('frogjump.achievements', JSON.stringify({ classic10: 1000 }));"
                         " localStorage.setItem('frogjump.stats', JSON.stringify({ jumps: 12000, bugs: 3 }));"
                         " localStorage.setItem('frogjump.scores.fixed', JSON.stringify([{ n: 'X', s: 60000, l: 12 }])); }")
    got = M.evaluate("Object.keys(ach.got)")
    check("classic5" in got and "jumps10k" in got and "score50k" in got and "classic20" not in got, "migration: " + str(got))
    check(not M.is_visible("#toast.show"), "no celebration for old progress")

    # ---------- without Supabase: only local content ----------
    ctx = b.new_context(viewport={"width": 390, "height": 844})
    E = ctx.new_page(); E.on("pageerror", lambda e: errors.append(str(e)))
    E.route("**/mp/config.js", lambda r: r.fulfill(status=200, content_type="text/javascript", body="window.FJ_CONFIG={};"))
    E.goto(URL); E.wait_for_load_state("load")
    E.click("#bProfile")
    check(not E.is_visible("#pfTabMore"), "without Supabase: no 'Mehr' tab")
    E.click("#pfTabs [data-tab=ach]")
    check(E.is_visible("#pfAch") and not E.is_visible("#pfMp") and not E.is_visible("#pfMove"), "without Supabase: no online parts")
    E.click("#bPfClose")
    E.screenshot(path="/tmp/profile-menu-mobile.png")
    b.close()
srv.shutdown()
print("errors:", errors or "none")
print("profile test passed" if ok and not errors else "profile test FAILED")
sys.exit(0 if ok and not errors else 1)
