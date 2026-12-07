#!/usr/bin/env python3
"""Daily visit card and wardrobe test (needs Python Playwright with Chromium).

The day counts when the app opens (brand-new players see no card), the card on the first
opening of a day (streak, week of lilies, new achievements and hats, next goal), once per day,
not with an invitation link, the December hat, the wardrobe in the profile (owned/locked hats,
choosing one, badge for multiplayer, transfer payload) and that every hat draws without errors.

    python3 tools/test/daily.py          (screenshots: /tmp/daily-*.png)
"""
import functools
import http.server
import os
import socketserver
import sys
import threading
from datetime import datetime

from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/index.html"
errors, ok = [], True


def check(cond, what):
    global ok
    print(("OK   " if cond else "FAIL ") + what)
    ok = ok and bool(cond)


def page(b, when):
    ctx = b.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
    pg = ctx.new_page()
    pg.clock.install(time=when)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(URL)
    pg.wait_for_selector("#ovMenu.show")
    return pg


def stats(pg):
    return pg.evaluate("JSON.parse(localStorage.getItem('frogjump.stats') || '{}')")


def seed(pg, **kw):
    """yesterday as last day, plus extra stats; wardrobe not yet seen (first start of this version)"""
    pg.evaluate("""kw => {
      const s = JSON.parse(localStorage.getItem('frogjump.stats') || '{}');
      Object.assign(s, { lastDay: dayKey(Date.now() - 864e5) }, kw);
      localStorage.setItem('frogjump.stats', JSON.stringify(s));
      localStorage.removeItem('frogjump.wardrobe');
    }""", kw)


def daily_shown(pg):
    return pg.evaluate("document.querySelector('#ovDaily').classList.contains('show')")


with sync_playwright() as p:
    b = p.chromium.launch()

    # ---------- brand-new player: day counted, no card ----------
    A = page(b, datetime(2026, 12, 7, 9, 0))
    check(not daily_shown(A), "brand-new player: no card, straight to the menu")
    s = stats(A)
    check(s.get("days") == 1 and s.get("dayStreak") == 1, f"opening counts the day: {s.get('days')} / {s.get('dayStreak')}")
    A.reload(); A.wait_for_selector("#ovMenu.show")
    check(not daily_shown(A) and stats(A).get("days") == 1, "same day again: no card, not counted twice")

    # ---------- next day: card with streak, achievements, hats ----------
    seed(A, days=2, dayStreak=2, bestStreak=2)
    A.reload()
    A.wait_for_selector("#ovDaily.show")
    txt = A.text_content("#ovDaily")
    check("Guten Morgen" in txt, "greeting by time of day")
    check("Tag 3 in Folge" in txt, "streak on the card: " + A.text_content("#dlStreak"))
    check(A.evaluate("document.querySelectorAll('#dlWeek span.on').length") == 3 and
          A.evaluate("document.querySelectorAll('#dlWeek span.today').length") == 1, "week of lilies: 3 done, today highlighted")
    check("Stammfrosch" in txt, "achievement unlocked on the card (Stammfrosch, 3 days)")
    check("Sonnenhut" in txt, "new hat on the card (Sonnenhut for 3 days in a row)")
    check("Taucherbrille" in A.text_content("#dlNext"), "next goal: " + A.text_content("#dlNext"))
    check("Weihnachtsmütze" in A.text_content("#dlNext"), "December: Santa hat as goal")
    check(A.is_visible("#bDailyHat"), "button to try a hat on")
    check(A.evaluate("!!JSON.parse(localStorage.getItem('frogjump.achievements')).days3"), "login achievement stored right away")
    check(A.evaluate("document.querySelector('#toast').classList.contains('show')") is False, "no toast on top of the card")
    A.screenshot(path="/tmp/daily-card.png")
    A.click("#bDailyGo")
    A.wait_for_selector("#ovMenu.show")
    check(not daily_shown(A), "Los geht's: back to the menu")
    A.reload(); A.wait_for_selector("#ovMenu.show"); A.wait_for_timeout(300)
    check(not daily_shown(A), "only once per day")

    # ---------- wardrobe ----------
    A.click("#bDailyHat") if A.is_visible("#bDailyHat") else A.click("#bProfile")
    A.wait_for_selector("#ovProfile.show")
    check(A.is_visible("#pfWardrobe"), "wardrobe section in the profile")
    check(A.evaluate("!document.querySelector('#pfHats [data-id=sun]').classList.contains('lock')"), "Sonnenhut owned")
    check(A.evaluate("document.querySelector('#pfHats [data-id=crown]').classList.contains('lock')"), "crown locked (rank)")
    A.click("#pfHats [data-id=crown]")
    check("Froschkönig" in A.text_content("#wdHint") and A.evaluate("wardrobe.data.hat") == "", "locked hat: shows the condition, not worn")
    A.click("#pfHats [data-id=sun]")
    check(A.evaluate("JSON.parse(localStorage.getItem('frogjump.wardrobe')).hat") == "sun", "choosing a hat stores it")
    check(A.evaluate("FJProfile.badge().hat") == "sun", "hat goes into the multiplayer badge")
    check(A.evaluate("profilePayload().wardrobe.hat") == "sun", "hat in the transfer payload")
    A.locator("#pfWardrobe").scroll_into_view_if_needed()
    A.screenshot(path="/tmp/daily-wardrobe.png")
    # every hat draws (preview canvas and on the pond)
    # patterns: second tab
    A.evaluate("""() => { const g = JSON.parse(localStorage.getItem('frogjump.achievements')); g.lvl10 = Date.now(); localStorage.setItem('frogjump.achievements', JSON.stringify(g)); ach.got.lvl10 = g.lvl10; }""")
    A.click("#wdTabPat")
    check(A.evaluate("document.querySelectorAll('#pfHats button').length") == 11, "patterns tab: 11 patterns")
    check(A.evaluate("!document.querySelector('#pfHats [data-id=stripes]').classList.contains('lock')") and
          A.evaluate("document.querySelector('#pfHats [data-id=gold]').classList.contains('lock')"), "Streifen owned (Level 10), Goldglanz locked")
    A.click("#pfHats [data-id=stripes]")
    check(A.evaluate("wardrobe.pattern()") == "stripes" and A.evaluate("FJProfile.badge().pat") == "stripes", "choosing a pattern stores it, badge carries it")
    check(A.evaluate("wardrobe.current()") == "sun", "hat stays when choosing a pattern")
    check(A.evaluate("profilePayload().wardrobe.pat") == "stripes", "pattern in the transfer payload")
    A.locator("#pfWardrobe").scroll_into_view_if_needed()
    A.screenshot(path="/tmp/daily-patterns.png")
    A.click("#wdTabHat")
    A.evaluate("""() => { for (const h of HATS) for (const q of PATS) { drawFrog(100, 100, 'left', 0.5, 1, 3, h.id, q.id); }
                        for (const h of HATS) { drawFrogInto(document.querySelector('#wdPrev'), 112, 88, h.id, 'gold', false); drawFrogMP(100, 100, 'up', 0, Date.now() + 999, true, 1, h.id, 'zebra'); } }""")
    check(not errors, "all hats draw without errors")
    hats = A.evaluate("FJ.setPeers([{ id: 'a', x: 1, y: 1, hat: 'tophat', pat: 'zebra' }, { id: 'b', x: 2, y: 1, hat: '<b>x', pat: 'evil' }]), mp.peers.map(q => q.hat + '/' + q.pat)")
    check(hats == ["tophat/zebra", "/"], f"multiplayer peers: known hats and patterns only {hats}")
    A.evaluate("FJ.setPeers([])")
    A.click("#ovProfile [data-close]") if A.locator("#ovProfile [data-close]").count() else None

    # ---------- streak broken; December hat ----------
    B = page(b, datetime(2026, 12, 9, 20, 0))
    B.evaluate("""() => { const s = JSON.parse(localStorage.getItem('frogjump.stats'));
        Object.assign(s, { days: 5, dayStreak: 4, bestStreak: 4, lastDay: dayKey(Date.now() - 3 * 864e5), xmasY: 2026, xmasN: 2 });
        localStorage.setItem('frogjump.stats', JSON.stringify(s));
        localStorage.setItem('frogjump.wardrobe', JSON.stringify({ hat: '', got: {}, seen: ['cap', 'sun'] })); }""")
    B.reload(); B.wait_for_selector("#ovDaily.show")
    check("Neue Serie" in B.text_content("#dlStreak") and "Guten Abend" in B.text_content("#dlHello"), "missed days: new streak, evening greeting")
    check("Weihnachtsmütze" in B.text_content("#dlNew"), "third December day: Santa hat")
    check(B.evaluate("wardrobe.owns('santa')"), "Santa hat owned")
    B.evaluate("wardrobe.set('santa')")
    check(B.evaluate("wardrobe.current()") == "santa", "Santa hat worn in December")

    C = page(b, datetime(2027, 1, 5, 12, 0))
    C.evaluate("""() => { localStorage.setItem('frogjump.wardrobe', JSON.stringify({ hat: 'santa', got: { santa: 1 }, seen: ['cap', 'santa'] })); }""")
    C.reload(); C.wait_for_selector("#ovMenu.show")
    check(C.evaluate("wardrobe.current()") == "", "Santa hat not drawn outside December")

    # ---------- invitation link: no card at once ----------
    D = page(b, datetime(2026, 12, 7, 9, 0))
    seed(D, days=3, dayStreak=1)
    D.goto(URL + "?raum=ABCD&mp=local")
    D.wait_for_timeout(1200)
    check(not daily_shown(D), "invitation link: no card on top of joining")
    check(D.evaluate("!!daily.pending"), "card kept for the menu")

    # ---------- first start of this version on an already counted day ----------
    E = page(b, datetime(2026, 12, 7, 9, 0))
    E.evaluate("""() => { localStorage.setItem('frogjump.achievements', JSON.stringify({ lvl5: 1, lvl10: 1, classic5: 1, score50k: 1, jumps1000: 1, days3: 1 }));
        localStorage.removeItem('frogjump.wardrobe'); }""")
    E.reload(); E.wait_for_selector("#ovMenu.show"); E.wait_for_timeout(400)
    check(not daily_shown(E) and "Garderobe" in E.text_content("#toast"), "existing player, day already counted: hint on the wardrobe")

    b.close()

print("errors:", "none" if not errors else errors)
print("daily test", "passed" if ok and not errors else "FAILED")
sys.exit(0 if ok and not errors else 1)
