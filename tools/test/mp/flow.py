import os
import subprocess, time, sys, os, json
from playwright.sync_api import sync_playwright

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
OUT = "/tmp/frogjump-mp-shots"
PORT = 8765
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "-d", REPO],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.8)
errors = []
LAND = "--land" in sys.argv

def shot(page, name):
    page.screenshot(path=f"{OUT}/{name}.png")

def st(page):
    return page.evaluate("FJMP.state()")

def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond: errors.append(msg)

try:
    with sync_playwright() as p:
        b = p.chromium.launch()
        vp = {"width": 844, "height": 390} if LAND else {"width": 390, "height": 844}
        ctx = b.new_context(viewport=vp, is_mobile=True, has_touch=True, device_scale_factor=2)
        # the Elo opt-in is pre-ticked; this test has no Supabase double (Elo is covered by rating.py)
        ctx.add_init_script("localStorage.setItem('frogjump.mpRated', '0')")
        pages = []
        for i in range(3):
            pg = ctx.new_page()
            pg.on("pageerror", lambda e, i=i: errors.append(f"p{i} pageerror {e}"))
            pg.on("console", lambda m, i=i: m.type == "error" and errors.append(f"p{i} console {m.text}"))
            pg.goto(f"http://localhost:{PORT}/index.html?mp=local")
            has = pg.evaluate("!!document.querySelector('script[src*=\"mp/ui.js\"]')")
            if not has:
                for s in ["mp/config.js", "mp/net.js", "mp/ui.js"]:
                    pg.add_script_tag(url=s)
            pg.evaluate("localStorage.removeItem('frogjump.mpname')")
            # achievements stage 2: own rank/title (stub over the profile) and round achievements (count calls)
            pg.evaluate("""i => { window.FJProfile = window.FJProfile || {}; window.__achCalls = [];
              window.FJProfile.badge = () => ({ icon: ['🐸', '🐟', '🥚'][i], rank: 'R', title: ['Käferjäger', 'Nachteule<b>', ''][i] });
              FJ.achRound = r => { window.__achCalls.push(r); return i === 2 ? [] : [{ icon: '👻', t: i ? 'Teichparty' : 'Geisterstunde', tier: 'Silber' }]; }; }""", i)
            pages.append(pg)
        A, B, C = pages
        pre = "L_" if LAND else ""
        shot(A, pre + "01_menu")
        names = ["Anna", "Ben", "Chris"]
        for pg, n in zip(pages, names):
            pg.evaluate("localStorage.removeItem('frogjump.name'); localStorage.removeItem('frogjump.mpname')"); pg.click("#bMp")  # tabs share storage: each one is a new device
            pg.wait_for_selector("#ovMpName.show")
            pg.fill("#mpName", n)
            if pg is A: shot(A, pre + "02_name")
            pg.click("#ovMpName .btn:not(.alt)")
            pg.wait_for_selector("#ovMpList.show")
        check(A.evaluate("localStorage.getItem('frogjump.mpname')") == "Chris", "name stored (last writer)")
        shot(A, pre + "03_list_empty")
        A.click("#ovMpList .btn:not(.alt)")
        A.wait_for_selector("#ovMpCreate.show")
        check(A.input_value("#ovMpCreate input") == "Annas Teich", "default room name")
        shot(A, pre + "04_create")
        A.click("#ovMpCreate .btn:not(.alt)")
        A.wait_for_selector("#ovMpRoom.show")
        code = st(A)["code"]
        check(code and len(code) == 4, f"room code {code}")
        # B sees room in list
        B.wait_for_selector("#ovMpList .mp-room", timeout=6000)
        shot(B, pre + "05_list_rooms")
        B.click("#ovMpList .mp-room .mp-small")
        B.wait_for_selector("#ovMpRoom.show", timeout=8000)
        C.fill("#ovMpList .mp-coderow input", code.lower())
        C.click("#ovMpList .mp-coderow .mp-small")
        C.wait_for_selector("#ovMpRoom.show", timeout=8000)
        time.sleep(1.5)
        # frog colours: all three share one browser profile (same favourite) but get different colours
        cols = [st(pg)["color"] for pg in pages]
        check(len(set(cols)) == 3 and min(cols) >= 0, f"three different frog colours {cols}")
        free = next(i for i in range(10) if i not in cols)
        B.click(f".mp-colors button:nth-child({free + 1})")
        time.sleep(0.8)
        check(st(B)["color"] == free, f"B picked colour {free}")
        check(A.is_disabled(f".mp-colors button:nth-child({free + 1})"), "colour of B is greyed out for A")
        A.click(f".mp-colors button:nth-child({free + 1})", force=True)
        time.sleep(0.4)
        check(st(A)["color"] != free, "A cannot take B's colour")
        # host settings
        A.click("#ovMpRoom .mp-seg [data-v='1']")   # lives 1
        A.click("#ovMpRoom .mp-seg [data-v='normal']")
        time.sleep(0.8)
        check(st(B)["settings"] == {"lives": 1, "mode": "grow", "buzz": "normal", "ponds": "own"}, f"settings at B {st(B)['settings']}")
        check(st(C)["settings"]["buzz"] == "normal", "settings at C")
        check(len(A.query_selector_all(".mp-players li")) == 3, "3 players listed")
        A.wait_for_function("document.querySelector('.mp-players').textContent.includes('Nachteule')", timeout=4000)
        pl = A.inner_text(".mp-players")
        check("🐸" in pl and "Käferjäger" in pl and "🐟" in pl and "Nachteule<b>" not in pl and A.query_selector(".mp-players b") is None,
              "rank icon and title next to names, sanitized: " + pl.replace("\n", " | "))
        check(not B.is_visible("#ovMpRoom .btn:not(.alt)"), "non-host has no start")
        shot(A, pre + "06_room_host")
        shot(B, pre + "07_room_guest")
        # start
        A.click("#ovMpRoom .btn:not(.alt)")
        A.wait_for_selector("#mpCountdown.show", timeout=3000)
        check(not A.evaluate("FJ.isMultiplayer()"), "countdown shown before the round starts")
        for pg in pages:
            pg.wait_for_function("FJMP.state().round && FJ.isMultiplayer()", timeout=8000)
        check(not A.is_visible("#mpCountdown span") or A.inner_text("#mpCountdown") == "Los!", "countdown finished")
        check(True, "round started on all")
        B.wait_for_function("document.querySelector('#mpBar').textContent.includes('🐸')", timeout=4000)
        check("🐟" in B.inner_text("#mpBar"), "rank icons in the mini ranking")
        check(B.evaluate("mp.color") == free, "B's frog has the chosen colour in the game")
        # simulate progress: B leads
        B.evaluate("game.score = 4000; game.level = 2")
        A.evaluate("game.score = 1500")
        time.sleep(1.5)
        sa = st(A)["round"]; bid = B.evaluate("FJMP.state().round") and None
        ids = {n: pg.evaluate("Object.keys(FJMP.state().round.prog)") for n, pg in zip(names, pages)}
        leaderA = sa["leader"]; leaderB = st(B)["round"]["leader"]
        check(leaderA == leaderB and leaderA is not None, f"leader agreed {leaderA}")
        shot(A, pre + "08_game")
        # C dies (1 life) -> ghost
        C.evaluate("game.state='play'; game.reserve=0; game.die('water')")
        C.wait_for_function("FJMP.state().round && FJMP.state().round.ghost", timeout=5000)
        C.wait_for_function("FJMP.state().round.hasSnap", timeout=5000)
        check(True, "C ghost with snapshot from leader")
        check(C.is_visible("#mpGhostIntro") and "Geister-Biene" in C.inner_text("#mpGhostIntro"), "intro explains the ghost")
        shot(C, pre + "09a_ghost_intro")
        C.click("#mpGhostIntro button")
        check(not C.is_visible("#mpGhostIntro"), "intro closes on tap")
        # move ghost by keys
        C.keyboard.down("ArrowLeft"); time.sleep(0.4); C.keyboard.up("ArrowLeft")
        my = st(C)["round"]["my"]
        check(my["x"] >= 0, f"ghost pos {my}")
        time.sleep(0.5)
        shot(C, pre + "09_ghost")
        # leader page receives ghost: B is leader (level 3)
        B.wait_for_function("FJMP.state().round.leader === FJMP.state().round && true || true")
        # buzz: only close to the leader's frog
        B.evaluate("game.state='play'")
        fx, fy = B.evaluate("[pond.fx, pond.fy]")
        C.evaluate(f"FJMP.ghostTo({fx} + 4, {fy})")
        time.sleep(0.4)
        check(C.is_disabled(".dpad .mp-gb-buzz"), "buzz disabled when far from the leader")
        check("Näher" in C.inner_text(".dpad .mp-gb-buzz"), "button says to get closer")
        check(C.is_visible(".dpad .mp-gb-buzz") and not C.is_visible(".dpad .mp-gb-eat"), "Erschrecken in the d-pad corner, no eat button")
        check(not C.is_visible("#mpBar .mp-gb"), "no duplicate buttons in the bar on touch")
        check("Erschrecken" in C.inner_text("#mpBar .mp-gl") and "blaue Punkte" in C.inner_text("#mpBar .mp-gl"), "hint explains both actions")
        C.evaluate(f"FJMP.ghostTo({fx} + 1, {fy})")
        time.sleep(0.4)
        C.click(".dpad .mp-gb-buzz")
        time.sleep(0.6)
        bl = st(C)["round"]["buzzLeft"]
        check(bl > 3000, f"C got buzzed cooldown {bl}")
        check(B.evaluate("game.buzzUntil > Date.now() - 2000"), "leader B was buzzed")
        check(C.evaluate("spec.buzzLocal > Date.now() - 3000"), "ghost C sees that the leader got scared")
        check(C.is_disabled(".dpad .mp-gb-buzz"), "buzz disabled during cooldown")
        shot(C, pre + "10_ghost_cooldown")
        shot(B, pre + "11_leader_with_ghost")
        # eat: put a blue bonus at ghost cell on B
        my = st(C)["round"]["my"]
        x, y = round(my["x"]), round(my["y"])
        B.evaluate(f"(()=>{{const c=pond.f[{x}][{y}]; c.s=0; c.decay=1; c.bonus=BONUS.SMALL;}})()")
        ok = False
        for _ in range(30):
            time.sleep(0.2)
            if B.evaluate(f"pond.f[{x}][{y}].bonus") == 0:
                ok = True; break
        check(ok, "flying over the blue point ate it (no button)")
        # leader B dies -> ghosts follow A
        B.evaluate("game.state='play'; game.reserve=0; game.die('water')")
        B.wait_for_function("FJMP.state().round.ghost", timeout=5000)
        aid = A.evaluate("Object.keys(FJMP.state().round.prog).find(id => FJMP.state().round.prog[id].alive)")
        C.wait_for_function(f"FJMP.state().round.leader === '{aid}' && FJMP.state().round.hasSnap", timeout=5000)
        check(True, "ghost follows new leader A")
        time.sleep(0.5)
        shot(A, pre + "12_new_leader")
        # A dies -> end
        A.evaluate("game.state='play'; game.reserve=0; game.die('water')")
        for pg in pages:
            pg.wait_for_selector("#ovMpEnd.show", timeout=8000)
        rk = st(A)["ranking"]
        for pg in pages:
            pg.wait_for_function("document.querySelectorAll('#mpEndAch div').length >= 3", timeout=5000)
        calls = [pg.evaluate("window.__achCalls") for pg in pages]
        check(all(len(c) == 1 for c in calls), f"achRound once per device: {[len(c) for c in calls]}")
        check(all(c[0]["players"] == 3 and 1 <= c[0]["place"] <= 3 for c in calls) and calls[0][0]["host"] and not calls[1][0]["host"],
              f"achRound data: {[c[0] for c in calls]}")
        check(calls[2][0]["ghostHits"] >= 1, "scare hits passed on")
        endC = C.inner_text("#mpEndAch")
        check("Neu freigeschaltet" in endC and "Anna: 👻 Geisterstunde · Silber" in endC and "Ben: 👻 Teichparty" in endC,
              "announcement on other players' end screen: " + endC.replace("\n", " | "))
        check("Du: 👻 Geisterstunde" in A.inner_text("#mpEndAch"), "own achievements as 'Du'")
        check("🐸" in A.inner_text("#ovMpEnd table") and "Käferjäger" in A.inner_text("#ovMpEnd table"), "rank and title in end ranking")
        check([r["name"] for r in rk][0] == "Ben", f"ranking {[(r['name'], r['level'], r['score']) for r in rk]}")
        shot(A, pre + "13_end_host"); shot(C, pre + "14_end_guest")
        # new round
        A.click("#ovMpEnd .btn:not(.alt)")
        for pg in pages:
            pg.wait_for_selector("#ovMpRoom.show", timeout=5000)
        check(not any(pg.evaluate("FJ.isMultiplayer()") for pg in pages), "stopMultiplayer everywhere")
        # B joinable again? (lobby status waiting) start round 2 and host leaves -> new host
        A.click("#ovMpRoom .btn:not(.alt)")
        for pg in pages:
            pg.wait_for_function("FJMP.state().round && FJMP.state().round.round === 2 && FJ.isMultiplayer()", timeout=8000)
        check(True, "round 2 started")
        A.click("#mpBar .mp-exit"); A.wait_for_selector("#ovMpLeave.show")
        shot(A, pre + "15_leave_confirm")
        A.click("#ovMpLeave .btn.alt")
        A.wait_for_selector("#ovMenu.show")
        B.wait_for_function("FJMP.state().host", timeout=8000)
        check(True, "B became host after A left")
        B.evaluate("game.state='play'; game.reserve=0; game.die('water')")
        C.evaluate("game.state='play'; game.reserve=0; game.die('water')")
        for pg in (B, C):
            pg.wait_for_selector("#ovMpEnd.show", timeout=8000)
        check(True, "new host ended round 2")
        shot(B, pre + "16_end_round2")
        B.click("#ovMpEnd .btn.alt"); B.wait_for_selector("#ovMenu.show")
        check(not B.evaluate("FJMP.state().inRoom"), "B left")
        b.close()
finally:
    srv.terminate()
print("errors:", errors if errors else "none")
