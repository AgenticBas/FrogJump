#!/usr/bin/env python3
"""Online leaderboard test (needs Python Playwright with Chromium).

Runs the real mp/leaderboard.js, but answers the Supabase RPC calls with a fake
server via request interception, so no network is needed. Checks: nothing is sent
on load, opt-in checkbox, name errors keep the dialog open, a successful entry opens
"Heute" with the entry highlighted, winners box, names are rendered as text (no HTML),
report button, local tab, offline message, no JS errors.

    python3 tools/test/board.py
"""
import asyncio
import functools
import http.server
import json
import os
import socketserver
import sys
import threading

from playwright.async_api import async_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    httpd = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}/"

EVIL = '<img src=x onerror="window.__xss=1">'


async def main():
    httpd, url = serve()
    calls = []
    state = {"offline": False, "mine": True, "best": None}

    async def fake(route, request):
        fn = request.url.rsplit("/", 1)[-1]
        body = json.loads(request.post_data or "{}")
        calls.append((fn, body))
        if state["offline"]:
            await route.abort()
            return
        if fn == "fj_submit_score":
            res = {"ok": False, "error": "name_banned"} if body["p_name"] == "Boese" else {"ok": True, "id": 42}
        elif fn == "fj_leaderboard":
            res = {"rows": [
                {"rank": 1, "id": 7, "name": EVIL, "score": 30000, "level": 5, "won": False, "me": False},
            ] + ([{"rank": 2, "id": 42, "name": "Oma", "score": 12345, "level": 3, "won": False, "me": True}] if state["mine"] else []),
               "mine": (state["best"] or {}).get(body["p_period"])}
        elif fn == "fj_champions":
            res = {"yesterday": {"name": EVIL, "score": 99999, "level": 9}, "last_week": None, "all_time": {"name": EVIL, "score": 99999, "level": 9}}
        elif fn == "fj_report_score":
            res = {"ok": True}
        else:
            res = {}
        await route.fulfill(status=200, content_type="application/json", body=json.dumps(res),
                            headers={"Access-Control-Allow-Origin": "*"})

    errors = []
    async with async_playwright() as p:
        b = await p.chromium.launch()
        page = await b.new_page(viewport={"width": 390, "height": 844})
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.route("**/rest/v1/rpc/*", fake)
        await page.goto(url + "index.html")
        await page.wait_for_timeout(800)
        assert not calls, f"requests on load: {calls}"

        # game over with an online-capable score
        await page.evaluate("() => { game.score = 12345; game.level = 2; game.playTicks = 60 * 120; game.gameOver(false); }")
        assert await page.is_visible("#onlineBox"), "opt-in checkbox missing"
        assert await page.is_checked("#onlineChk"), "opt-in must start ticked"
        assert not await page.is_visible("#onlineBest"), "no best-run note without an own entry"

        await page.fill("#name", "a.b")                       # invalid characters: caught locally
        await page.click("#bOverOk")
        assert "Buchstaben" in await page.text_content("#nameErr")
        assert not calls

        await page.fill("#name", "Boese")                     # server refuses the name
        await page.click("#bOverOk")
        await page.wait_for_timeout(300)
        assert "nicht erlaubt" in await page.text_content("#nameErr"), await page.text_content("#nameErr")
        assert await page.is_visible("#ovOver"), "dialog must stay open"

        await page.fill("#name", "Oma")
        await page.click("#bOverOk")
        await page.wait_for_selector("#ovScores.show")
        await page.wait_for_function("document.querySelectorAll('#hsTable tr').length >= 2")
        sub = [c for c in calls if c[0] == "fj_submit_score"][-1][1]
        assert sub["p_score"] == 12345 and sub["p_level"] == 3 and sub["p_mode"] in ("grow", "fixed"), sub
        assert sub["p_duration"] == 120 and len(sub["p_device"]) == 36, sub
        assert await page.get_attribute("#hsTabs button.on", "data-p") == "day"
        me = await page.text_content("#hsTable tr.me")
        assert "Oma" in me and "12.345" in me, me
        champs = await page.text_content("#hsChamps")
        assert "Sieger gestern" in champs and EVIL in champs, champs
        assert await page.evaluate("!window.__xss && !document.querySelector('#ovScores img')"), "name rendered as HTML"
        await page.screenshot(path="/tmp/frogjump-board.png")

        # report: first tap asks, second sends (allowed because this device has an own entry)
        flag = page.locator("#hsTable tr:not(.me) td.f button").first
        await flag.click()
        assert (await flag.text_content()) == "Melden?"
        await flag.click()
        await page.wait_for_timeout(300)
        assert any(c[0] == "fj_report_score" and c[1]["p_id"] == 7 for c in calls)
        assert (await flag.text_content()) == "✓"

        # a device without own entry sees no report buttons
        await page.evaluate("() => { localStorage.removeItem('frogjump.onlineEntry'); }")
        state["mine"] = False
        await page.click("#hsTabs button[data-p=all]")
        await page.wait_for_function("document.querySelectorAll('#hsTable tr').length >= 1 && !document.querySelector('#hsTable').textContent.includes('Lade')")
        assert await page.locator("#hsTable td.f button").count() == 0, "report button without own entry"
        assert "⚑" not in await page.text_content("#hsNote")
        state["mine"] = True

        # goal line during a run: own record, then today's winner (fake: L5 30.000), then the all-time winner (L9 99.999)
        await page.evaluate("() => { localStorage.setItem('frogjump.scores', JSON.stringify([{ n: 'Oma', s: 5000, l: 3 }])); mode = 'grow'; game.newGame(); }")
        await page.wait_for_function("!!goals.all")
        await page.evaluate("() => { game.state = 'play'; game.level = 2; game.score = 1000; hud(); }")
        t = await page.text_content("#goalLine"); assert "Rekord: noch 4.000 Punkte" in t, t
        await page.evaluate("() => { game.level = 3; game.score = 6000; hud(); }")
        t = await page.text_content("#goalLine"); assert "Tagessieg: Level 5 erreichen" in t, t
        await page.evaluate("() => { game.level = 5; game.score = 6000; hud(); }")
        t = await page.text_content("#goalLine"); assert "Gesamtsieg: Level 9 erreichen" in t, t
        await page.evaluate("() => { game.level = 9; game.score = 100000; hud(); }")
        t = await page.text_content("#goalLine"); assert "vor dem Gesamtsieger" in t, t
        await page.evaluate("() => game.gameOver(false)")
        assert not await page.is_visible("#goalLine"), "goal line only while playing"
        await page.click("#bOverMenu")
        await page.wait_for_selector("#ovMenu.show")

        # only the best run per device counts: a weaker run is not offered, a better one says which list it improves
        await page.evaluate("() => localStorage.setItem('frogjump.onlineEntry', 'true')")
        state["best"] = {p: {"rank": 3, "id": 9, "name": "Oma", "score": 50000, "level": 6, "me": True} for p in ("day", "week", "all")}
        n_sub = len([c for c in calls if c[0] == "fj_submit_score"])
        await page.evaluate("() => { game.score = 2000; game.level = 1; game.playTicks = 60 * 60; game.gameOver(false); }")
        await page.wait_for_selector("#onlineBest", state="visible")
        assert "Bestwert heute ist besser" in await page.text_content("#onlineBest")
        assert not await page.is_visible("#onlineBox") and not await page.is_checked("#onlineChk")
        await page.click("#bOverOk")
        await page.wait_for_selector("#ovScores.show")
        assert len([c for c in calls if c[0] == "fj_submit_score"]) == n_sub, "weaker run must not be sent"
        state["best"]["day"] = {"rank": 3, "id": 9, "name": "Oma", "score": 1000, "level": 2, "me": True}
        await page.evaluate("() => { game.score = 2000; game.level = 1; game.playTicks = 60 * 60; game.gameOver(false); }")
        await page.wait_for_selector("#onlineBest", state="visible")
        assert "Tages-Bestwert" in await page.text_content("#onlineBest")
        assert await page.is_visible("#onlineBox") and await page.is_checked("#onlineChk")
        state["best"] = None
        await page.evaluate("() => { game.score = 2000; game.level = 1; game.playTicks = 60 * 60; game.gameOver(false); }")
        await page.wait_for_selector("#onlineBest", state="visible")
        t = await page.text_content("#onlineBest"); assert "erster Eintrag" in t, t
        await page.click("#bOverMenu")

        # local tab
        await page.click("#bScores")
        await page.click("#hsTabs button[data-p=local]")
        assert "Oma" in await page.text_content("#hsTable")

        # offline
        state["offline"] = True
        await page.click("#hsTabs button[data-p=week]")
        await page.wait_for_timeout(500)
        assert "Keine Verbindung" in await page.text_content("#hsTable")

        # without a Supabase project: no tabs, no checkbox
        page2 = await b.new_page()
        await page2.route("**/mp/config.js", lambda r: r.fulfill(status=200, content_type="text/javascript", body="window.FJ_CONFIG={};"))
        await page2.goto(url + "index.html")
        await page2.evaluate("() => { game.score = 500; game.level = 0; game.gameOver(false); }")
        assert not await page2.is_visible("#onlineBox")
        await page2.evaluate("() => showOverlay('ovScores')")
        assert not await page2.is_visible("#hsTabs")
        await b.close()
    httpd.shutdown()
    print("errors:", errors or "none")
    print("board test passed" if not errors else "board test FAILED")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    asyncio.run(main())
