#!/usr/bin/env python3
"""Rename test (needs Python Playwright with Chromium).

Changing the profile name: the current name is visible (menu chip, header and side panel on
desktop), a rename renames the own entries in the device lists, and, only when the device has
something online, asks the server (fj_rename_player) so online entries and Elo rows follow.
Name errors from the server block the rename, a missing connection does not (retried later).
Game over with a new name renames online first but keeps the older device entries.

    python3 tools/test/rename.py          (screenshots: /tmp/rename-*.png)
"""
import functools
import http.server
import json
import os
import socketserver
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/index.html"
errors, ok, calls = [], True, []
net = {"down": False}


def check(cond, msg):
    global ok
    print(("OK   " if cond else "FAIL ") + msg)
    ok = ok and bool(cond)


def fake(route, request):
    fn = request.url.rsplit("/", 1)[-1]
    body = json.loads(request.post_data or "{}")
    calls.append((fn, body))
    if fn == "fj_rename_player" and net["down"]:
        route.abort()
        return
    if fn == "fj_rename_player":
        res = {"ok": False, "error": "name_taken"} if body["p_name"] == "Taken" else {"ok": True, "scores": 2, "rating": 1}
    elif fn == "fj_submit_score":
        res = {"ok": True, "id": 7}
    elif fn == "fj_leaderboard":
        res = {"rows": [], "mine": None}
    elif fn == "fj_mp_leaderboard":
        res = {"season": "2026-12", "rows": [], "mine": {"rank": 3, "rating": 1123, "rounds": 7, "wins": 2}, "champion": None}
    elif fn == "fj_mp_profile":
        res = {"badges": []}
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
    pg.goto(URL)
    pg.wait_for_load_state("load")
    return pg


def ls(pg, k):
    v = pg.evaluate(f"localStorage.getItem({json.dumps(k)})")
    return json.loads(v) if v else None


def renames():
    return [c[1] for c in calls if c[0] == "fj_rename_player"]


def save(pg, name):
    pg.fill("#pfName", name)
    pg.click("#bPfName")
    pg.wait_for_function("document.querySelector('#pfNameOk').textContent || document.querySelector('#pfNameErr').textContent")


with sync_playwright() as p:
    b = p.chromium.launch()

    # ---------- no name yet: the chip asks for one ----------
    A = new_page(b)
    check("Namen festlegen" in A.text_content("#bWho"), "menu chip asks for a name")
    A.click("#bWho")
    A.wait_for_selector("#ovProfile.show")
    check(A.evaluate("document.activeElement.id") == "pfName", "chip opens the profile with the name field focused")
    save(A, "Lena")
    check(ls(A, "frogjump.name") == "Lena", "name saved")
    check(not renames(), "nothing sent without online data")
    A.click("#bPfClose")
    check(A.text_content("#whoName") == "Lena" and A.is_visible("#whoEdit"), "menu chip shows the current name")
    A.screenshot(path="/tmp/rename-menu-mobile.png")

    # ---------- rename with device entries and online data ----------
    B = new_page(b, init="if (!sessionStorage.x) { sessionStorage.x = 1; localStorage.setItem('frogjump.name', '\"Basti\"');"
                         " localStorage.setItem('frogjump.onlineEntry', 'true');"
                         " localStorage.setItem('frogjump.scores', JSON.stringify([{ n: 'Basti', s: 900, l: 3 }, { n: 'Oma', s: 500, l: 2 }]));"
                         " localStorage.setItem('frogjump.scores.fixed', JSON.stringify([{ n: 'Basti', s: 300, l: 1 }])); }")
    B.click("#bProfile")
    save(B, "Taken")
    check("schon jemand" in B.text_content("#pfNameErr"), "name taken online: refused")
    check(ls(B, "frogjump.name") == "Basti", "name unchanged after refusal")
    save(B, "Sebastian")
    r = renames()[-1]
    check(r["p_name"] == "Sebastian" and r["p_device"] == B.evaluate("FJBoard.device()"), "server asked with device and new name")
    check("Einträge" in B.text_content("#pfNameOk"), "message: entries renamed too")
    sc = ls(B, "frogjump.scores")
    check([e["n"] for e in sc] == ["Sebastian", "Oma"], "device list: own entries renamed, others kept " + str(sc))
    check(ls(B, "frogjump.scores.fixed")[0]["n"] == "Sebastian", "classic list renamed too")
    check(B.evaluate("localStorage.getItem('frogjump.mpname')") == "Sebastian", "multiplayer name follows")
    check(not ls(B, "frogjump.nameSync"), "nothing pending")

    # ---------- offline: saved locally, retried later ----------
    net["down"] = True
    save(B, "Sebi")
    check(ls(B, "frogjump.name") == "Sebi" and ls(B, "frogjump.nameSync") is True, "offline: saved, online rename pending")
    check("nachgezogen" in B.text_content("#pfNameOk"), "offline message")
    net["down"] = False
    n0 = len(renames())
    B.click("#bPfClose"); B.click("#bProfile")
    B.wait_for_function("localStorage.getItem('frogjump.nameSync') === 'false'")
    check(len(renames()) == n0 + 1 and renames()[-1]["p_name"] == "Sebi", "pending rename sent when the profile opens")
    B.click("#bPfClose")

    # ---------- game over with a new name: online first, device entries stay ----------
    B.evaluate("() => { store.set('online', true); game.score = 1234; game.level = 1; game.gameOver(false); }")
    check(B.input_value("#name") == "Sebi", "game over uses the profile name")
    B.click("#nameEdit")
    B.fill("#name", "Taken"); B.click("#bOverOk")
    B.wait_for_function("document.querySelector('#nameErr').textContent.length > 0")
    check("schon jemand" in B.text_content("#nameErr") and not [c for c in calls if c[0] == "fj_submit_score"], "taken name: no entry")
    B.fill("#name", "Papa"); B.click("#bOverOk")
    B.wait_for_selector("#ovScores.show")
    sub = [c[1] for c in calls if c[0] == "fj_submit_score"][-1]
    check(renames()[-1]["p_name"] == "Papa" and sub["p_name"] == "Papa", "rename before the online entry")
    names = [e["n"] for e in ls(B, "frogjump.scores")]
    check(ls(B, "frogjump.name") == "Papa" and "Sebi" in names and "Papa" in names, "profile renamed, older device entries kept " + str(names))

    # ---------- desktop: header and side panel ----------
    D = new_page(b, 1366, 768, init="if (!sessionStorage.x) { sessionStorage.x = 1; localStorage.setItem('frogjump.name', '\"Sebastian\"');"
                                    " localStorage.setItem('frogjump.achievements', JSON.stringify({ lvl5: 1, clean1: 2 }));"
                                    " localStorage.setItem('frogjump.eloCache', JSON.stringify({ rating: 1123, icon: '🥇' })); }")
    D.wait_for_function("getComputedStyle(document.querySelector('#side')).display !== 'none'")
    check(D.text_content("#sideWho") == "Sebastian" and D.text_content("#whoH") == "Sebastian", "desktop start page: side panel shows the player")
    D.screenshot(path="/tmp/rename-menu-desktop.png")
    D.click("#bWho")
    D.wait_for_selector("#ovProfile.show")
    D.click("#bPfClose")
    D.click("#bSolo"); D.click("#bPlay")
    D.wait_for_function("getComputedStyle(document.querySelector('#side')).display !== 'none'")
    check(D.text_content("#sideWho") == "Sebastian", "side panel: current player")
    s = D.text_content("#sideWhoSub")
    check(("2/" + str(D.evaluate("ACH.length")) + " Erfolge") in s and "1123" in s, "side panel: achievements and Elo " + s)
    D.wait_for_timeout(300)
    D.screenshot(path="/tmp/rename-side-desktop.png")
    M = new_page(b)
    check(not M.is_visible("#bWhoH"), "phone: no header name (chip in the menu instead)")
    b.close()
srv.shutdown()
print("errors:", errors or "none")
print("rename test passed" if ok and not errors else "rename test FAILED")
sys.exit(0 if ok and not errors else 1)
