import os
"""Local-transport tests for mp/net.js: several pages in one browser context (BroadcastChannel)."""
import http.server, socketserver, threading, functools, time, sys
from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
handler = functools.partial(Quiet, directory=ROOT)
class TS(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
srv = TS(("127.0.0.1", 0), handler)
PORT = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{PORT}/tools/test/mp/test.html"

fails = []
def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  -> {info}"))
    if not cond: fails.append(name)

def wait_until(fn, timeout=8.0, step=0.1):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v: return v
        time.sleep(step)
    return fn()

with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context()
    errors = []
    def page(name):
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.goto(URL)
        pg.evaluate("n => mk(n)", name)
        return pg

    # --- lobby + create ---
    watcher = page("Watcher"); watcher.evaluate("watch()")
    host = page("Anna")
    r = host.evaluate("create('Teich 1', true)")
    check("create public room returns host", r["host"] and len(r["code"]) == 4, r)
    code = r["code"]
    priv = page("Bert")
    rp = priv.evaluate("create('Geheim', false)")
    pcode = rp["code"]
    check("codes differ", code != pcode)
    lobby = wait_until(lambda: watcher.evaluate("state.lobby") and len(watcher.evaluate("state.lobby")) >= 1 and watcher.evaluate("state.lobby"))
    time.sleep(1.5)
    lobby = watcher.evaluate("state.lobby")
    check("lobby lists public room only", [x["code"] for x in lobby] == [code], lobby)
    check("lobby entry fields", lobby and lobby[0] == {"code": code, "name": "Teich 1", "hostName": "Anna",
          "count": 1, "max": 10, "status": "waiting", "public": True}, lobby)

    # --- join ---
    c1 = page("Carl")
    j = c1.evaluate("c => join(c)", code)
    check("join public room", j.get("code") == code and not j["host"] and j["name"] == "Teich 1", j)
    pl = wait_until(lambda: len(host.evaluate("state.players") or []) == 2 and host.evaluate("state.players"))
    check("host sees 2 players, host first", pl and [x["name"] for x in pl] == ["Anna", "Carl"] and pl[0]["isHost"], pl)
    check("joiner sees same list", [x["name"] for x in c1.evaluate("state.room.players()")] == ["Anna", "Carl"])
    check("lobby count updates", wait_until(lambda: (watcher.evaluate("state.lobby") or [{}])[0].get("count") == 2))

    # join lower-case code, private room
    c2 = page("Dora")
    jp = c2.evaluate("c => join(c)", pcode.lower())
    check("join private room by code", jp.get("code") == pcode, jp)
    nf = page("Emil")
    t0 = time.time(); e = nf.evaluate("join('ZZZZ')"); dt = time.time() - t0
    check("unknown code -> notfound in ~3s", e.get("error") == "notfound" and 2.5 < dt < 6, (e, dt))
    check("invalid code -> notfound fast", nf.evaluate("join('I0O1')").get("error") == "notfound")

    # --- send / on, no self delivery ---
    host.evaluate("state.room.send('msg', {a: 1})")
    got = wait_until(lambda: c1.evaluate("state.msgs"))
    ids = {pg: pg.evaluate("net.id") for pg in (host, c1)}
    check("message delivered with fromId", got and got[0]["p"] == {"a": 1} and got[0]["from"] == ids[host], got)
    time.sleep(0.5)
    check("no self delivery", host.evaluate("state.msgs") == [], host.evaluate("state.msgs"))
    check("no cross-room delivery", c2.evaluate("state.msgs") == [] and watcher.evaluate("state.msgs") == [])
    check("reserved event cannot be sent", host.evaluate("state.room.send('players', 1)") is False)

    # rate limit: 40 non-coalescable messages arrive in order; 40 'snap' coalesce, last one arrives
    c1.evaluate("state.msgs = []")
    host.evaluate("for (let i = 0; i < 40; i++) state.room.send('burst', i)")
    host.evaluate("for (let i = 0; i < 40; i++) state.room.send('snap', i)")
    t0 = time.time()
    wait_until(lambda: any(m.get("e") == "snap" and m["p"] == 39 for m in c1.evaluate("state.msgs")), 10)
    msgs = c1.evaluate("state.msgs")
    burst = [m["p"] for m in msgs if m.get("e") == "burst"]
    snaps = [m["p"] for m in msgs if m.get("e") == "snap"]
    check("burst all delivered in order", burst == list(range(40)), burst)
    check("snaps coalesced, latest delivered", snaps and snaps[-1] == 39 and len(snaps) < 40, snaps)
    # since the budget sharing, waiting messages leave as bundles (up to 12 per broadcast): fast, in order
    check("bundled: 80 messages delivered within 3 s", time.time() - t0 < 3.0, time.time() - t0)

    # --- running ---
    check("non-host cannot setStatus", c1.evaluate("state.room.setStatus('running')") is False)
    check("host setStatus", host.evaluate("state.room.setStatus('running')") is True)
    check("lobby shows running", wait_until(lambda: (watcher.evaluate("state.lobby") or [{}])[0].get("status") == "running"))
    check("member sees status running", wait_until(lambda: c1.evaluate("state.room.status") == "running"))
    r2 = page("Fritz")
    check("join running -> running", r2.evaluate("c => join(c)", code).get("error") == "running")
    c2.evaluate("") ; priv.evaluate("state.room.setStatus('running')")
    r3 = page("Gabi")
    check("join running private -> running", r3.evaluate("c => join(c)", pcode).get("error") == "running")
    host.evaluate("state.room.setStatus('waiting')")
    priv.evaluate("state.room.setStatus('waiting')")
    time.sleep(0.5)

    # --- full: fill public room to 10 ---
    extra = [r2, r3, nf]
    for i in range(5):
        extra.append(page(f"P{i}"))
    joined = 2
    for pg in extra[:8]:
        res = pg.evaluate("c => join(c)", code)
        if res.get("code") == code: joined += 1
        else: print("   unexpected", res)
    check("10 players in room", wait_until(lambda: len(host.evaluate("state.room.players()")) == 10), host.evaluate("state.room.players().length"))
    late = page("Late")
    check("11th -> full", late.evaluate("c => join(c)", code).get("error") == "full")
    check("lobby count 10", wait_until(lambda: (watcher.evaluate("state.lobby") or [{}])[0].get("count") == 10))

    # --- host migration (page closed) ---
    for pg in extra[:8]:
        pg.evaluate("state.room.leave()")
    wait_until(lambda: len(host.evaluate("state.room.players()")) == 2)
    t0 = time.time()
    host.close()
    ok = wait_until(lambda: c1.evaluate("state.room.isHost()"), 8)
    dt = time.time() - t0
    check("next player becomes host after host page closes", ok, dt)
    print(f"   migration took {dt:.1f}s")
    check("'host' event fired once", c1.evaluate("state.hostEvents") == 1, c1.evaluate("state.hostEvents"))
    check("players list after migration", [x["name"] for x in c1.evaluate("state.players")] == ["Carl"], c1.evaluate("state.players"))
    lob = wait_until(lambda: (lambda l: l if l and l[0]["hostName"] == "Carl" else None)(watcher.evaluate("state.lobby")), 8)
    check("lobby taken over by new host", lob and len(lob) == 1 and lob[0]["code"] == code and lob[0]["count"] == 1, watcher.evaluate("state.lobby"))

    # --- private room host leaves via room.leave() ---
    priv.evaluate("state.room.leave()")
    check("private: joiner becomes host", wait_until(lambda: c2.evaluate("state.room.isHost()"), 3))
    time.sleep(0.5)
    check("private room still not in lobby", [x["code"] for x in watcher.evaluate("state.lobby")] == [code])

    # --- leave last member: room disappears ---
    c1.evaluate("state.room.leave()")
    check("lobby empty after last leaves", wait_until(lambda: watcher.evaluate("state.lobby") == [], 3), watcher.evaluate("state.lobby"))
    rj = late.evaluate("c => join(c)", code)
    check("join empty room -> notfound", rj.get("error") == "notfound", rj)

    # setName propagates
    c2.evaluate("net.setName('Doro')")
    other = page("Hans"); other.evaluate("c => join(c)", pcode)
    check("setName propagates", "Doro" in [x["name"] for x in other.evaluate("state.room.players()")])

    # --- crashed host (no clean bye): presence timeout -> migration ---
    other.evaluate("state.hostEvents = 0")
    c2.evaluate("net.close = function () {}")  # simulate crash: pagehide cleanup does nothing
    t0 = time.time(); c2.close()
    ok = wait_until(lambda: other.evaluate("state.room.isHost()"), 10)
    dt = time.time() - t0
    check("migration after host crash via timeout (3-7s)", ok and 3 < dt < 7.5, dt)
    print(f"   crash migration took {dt:.1f}s")
    check("'host' event after crash", other.evaluate("state.hostEvents") == 1)

    # --- join race at 9/10: two join simultaneously -> exactly one gets in ---
    h = page("H"); rc = h.evaluate("create('Race', true)")["code"]
    mem = [page(f"M{i}") for i in range(8)]
    for pg in mem: pg.evaluate("c => join(c)", rc)
    a, b = page("A"), page("B")
    for pg in (a, b): pg.evaluate("c => { window.jr = join(c); }", rc)
    ra, rb = a.evaluate("jr"), b.evaluate("jr")
    oks = [x for x in (ra, rb) if x.get("code") == rc]
    fulls = [x for x in (ra, rb) if x.get("error") == "full"]
    check("simultaneous join at 9/10: one in, one full", len(oks) == 1 and len(fulls) == 1, (ra, rb))
    check("room has exactly 10", wait_until(lambda: len(h.evaluate("state.room.players()")) == 10, 3), h.evaluate("state.room.players().length"))

    check("no page errors", not errors, errors)
    browser.close()

srv.shutdown()
print("\nRESULT:", "ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
