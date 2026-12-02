import os
"""Supabase-transport unit test for mp/net.js with an injected fake WebSocket + fake Realtime server."""
import http.server, socketserver, threading, functools, sys, json
from playwright.sync_api import sync_playwright

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/tools/test/mp/supa.html"

fails = []
def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  -> {json.dumps(info, default=str)[:600]}"))
    if not cond: fails.append(name)

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(URL)

    check("auto without config -> null", pg.evaluate("FJNet.create({transport:'auto'}) === null"))
    check("auto with config -> supabase net", pg.evaluate("!!FJNet.create({transport:'auto', supabaseUrl:'https://x.supabase.co', supabaseAnonKey:'k', WebSocketImpl: FakeWS})"))
    check("ws url", pg.evaluate("FJNet._wsUrl('https://abc.supabase.co/', 'AN ON')") ==
          "wss://abc.supabase.co/realtime/v1/websocket?apikey=AN%20ON&vsn=1.0.0")

    r = pg.evaluate("""async () => {
      const a = mkSupa('Anna'), b = mkSupa('Bert'), w = mkSupa('Wim');
      window.A = a; window.B = b;
      let lobby = null; w.watchLobby(r => lobby = r);
      const ra = await a.createRoom({ name: 'Teich', public: true }); window.RA = ra;
      await sleep(300);
      const lobby1 = lobby;
      const rb = await b.joinRoom(ra.code.toLowerCase()); window.RB = rb;
      const gotB = [], gotA = [], hostEv = [];
      rb.on('msg', (p, f) => gotB.push([p, f])); ra.on('msg', (p, f) => gotA.push([p, f]));
      rb.on('host', () => hostEv.push('B'));
      await sleep(200);
      ra.send('msg', { x: 1 });
      await sleep(100);
      return { code: ra.code, lobby1, lobby2: lobby, playersA: ra.players(), playersB: rb.players(),
               gotB, gotA, aId: a.id, bId: b.id, wsUrl: server.sockets[0].url };
    }""")
    code = r["code"]
    check("lobby lists room via presence", r["lobby1"] and r["lobby1"][0]["code"] == code and r["lobby1"][0]["count"] == 1, r["lobby1"])
    check("lobby count 2 after join", r["lobby2"] and r["lobby2"][0]["count"] == 2, r["lobby2"])
    check("players both sides", [x["name"] for x in r["playersA"]] == ["Anna", "Bert"] == [x["name"] for x in r["playersB"]], r)
    check("broadcast delivered with fromId", r["gotB"] == [[{"x": 1}, r["aId"]]], r["gotB"])
    check("no self delivery", r["gotA"] == [])
    check("socket url", r["wsUrl"] == "wss://abc.supabase.co/realtime/v1/websocket?apikey=ANON&vsn=1.0.0", r["wsUrl"])

    frames = pg.evaluate("server.frames")
    joins = [f["m"] for f in frames if f["m"]["event"] == "phx_join"]
    j = next(m for m in joins if m["topic"] == f"realtime:frogjump-room-{code}")
    check("phx_join shape", j["payload"]["config"]["broadcast"] == {"self": False, "ack": False}
          and j["payload"]["config"]["presence"]["key"] == r["aId"] and j["payload"]["config"]["private"] is False
          and j["payload"]["access_token"] == "ANON" and j["ref"] == j["join_ref"] and isinstance(j["ref"], str), j)
    check("lobby topic", any(m["topic"] == "realtime:frogjump-lobby" for m in joins))
    tr = [f["m"] for f in frames if f["m"]["event"] == "presence" and f["m"]["topic"].endswith(code)]
    check("presence track shape", tr and tr[0]["payload"]["type"] == "presence" and tr[0]["payload"]["event"] == "track"
          and set(tr[0]["payload"]["payload"]) >= {"id", "name", "joinedAt"} and tr[0]["join_ref"], tr[:1])
    lt = [f["m"] for f in frames if f["m"]["event"] == "presence" and f["m"]["topic"] == "realtime:frogjump-lobby"]
    check("lobby track meta", lt and {k: lt[-1]["payload"]["payload"][k] for k in ("code", "name", "hostName", "max", "status", "public")}
          == {"code": code, "name": "Teich", "hostName": "Anna", "max": 10, "status": "waiting", "public": True}, lt[-1:])
    bc = [f["m"] for f in frames if f["m"]["event"] == "broadcast"]
    check("broadcast shape", bc and bc[0]["payload"] == {"type": "broadcast", "event": "msg", "payload": {"f": r["aId"], "d": {"x": 1}}}, bc[:1])

    # heartbeat
    pg.evaluate("sleep(450)")
    hb = [f["m"] for f in pg.evaluate("server.frames") if f["m"]["topic"] == "phoenix"]
    check("heartbeat shape", hb and hb[0]["event"] == "heartbeat" and hb[0]["payload"] == {} and hb[0]["ref"], hb[:1])

    # status running -> join rejected (from room presence), not found, full error codes
    r2 = pg.evaluate("""async () => {
      RA.setStatus('running'); await sleep(100);
      const c = mkSupa('Cleo');
      const e1 = await c.joinRoom(RA.code).then(() => 'ok', e => e.code);
      const e2 = await c.joinRoom('QQQQ').then(() => 'ok', e => e.code);
      RA.setStatus('waiting'); await sleep(50);
      return { e1, e2, statusB: RB.status };
    }""")
    check("running -> 'running'", r2["e1"] == "running", r2)
    check("unknown -> 'notfound'", r2["e2"] == "notfound", r2)

    # reconnect: server kills A's socket -> rejoin + re-track, B sees A again, connection events
    r3 = pg.evaluate("""async () => {
      const ev = []; RA.on('connection', s => ev.push(s.connected));
      const before = server.frames.length;
      const aSock = server.sockets.filter(s => s.readyState === 1).find(s => [...server.members('realtime:frogjump-room-' + RA.code).keys()].includes(s) && server.members('realtime:frogjump-room-' + RA.code).get(s).key === A.id);
      server.kill(aSock.n);
      await sleep(30); const midB = RB.players().length;
      await sleep(400);
      const after = server.frames.slice(before).map(f => f.m.event + ':' + f.m.topic + (f.m.payload && f.m.payload.event ? ':' + f.m.payload.event : ''));
      return { ev, midB, playersB: RB.players().map(p => p.name), after, isHostA: RA.isHost() };
    }""")
    check("connection events false then true", r3["ev"][:1] == [False] and True in r3["ev"], r3["ev"])
    check("rejoin + re-track after reconnect", any(x.startswith("phx_join:realtime:frogjump-room") for x in r3["after"])
          and any(x.startswith("presence:realtime:frogjump-room") and x.endswith("track") for x in r3["after"])
          and any(x.startswith("presence:realtime:frogjump-lobby") for x in r3["after"]), r3["after"])
    check("B sees A again after reconnect (A still host)", r3["playersB"] == ["Anna", "Bert"] and r3["isHostA"], r3)

    # heartbeat timeout -> reconnect
    r4 = pg.evaluate("""async () => {
      const n0 = server.sockets.length; server.silentHb = true; await sleep(500); server.silentHb = false; await sleep(300);
      return { newSockets: server.sockets.length - n0, playersB: RB.players().map(p => p.name) };
    }""")
    check("missing heartbeat reply -> reconnect", r4["newSockets"] >= 1 and r4["playersB"] == ["Anna", "Bert"], r4)

    # join refused -> network error
    r5 = pg.evaluate("""async () => {
      server.refuse['realtime:frogjump-room-WXYZ'] = true;
      const d = mkSupa('Dan');
      return await d.joinRoom('WXYZ').then(() => 'ok', e => e.code);
    }""")
    check("phx_reply error -> rejected with code 'network'", r5 == "network", r5)

    # host leaves -> B becomes host, takes over lobby; leave sends untrack + phx_leave
    r6 = pg.evaluate("""async () => {
      let hosted = 0; RB.on('host', () => hosted++);
      const before = server.frames.length;
      RA.leave(); await sleep(150);
      const out = server.frames.slice(before).filter(f => f.m.topic !== 'phoenix').map(f => f.m.event + (f.m.payload && f.m.payload.event ? ':' + f.m.payload.event : ''));
      const w = mkSupa('W2'); let lob = null; w.watchLobby(r => lob = r); await sleep(300);
      return { hosted, isHost: RB.isHost(), out, lob };
    }""")
    check("host migration over supabase", r6["hosted"] == 1 and r6["isHost"], r6)
    check("leave sends untrack + phx_leave", "presence:untrack" in r6["out"] and "phx_leave" in r6["out"], r6["out"])
    check("lobby taken over by new host", r6["lob"] and r6["lob"][0]["hostName"] == "Bert" and r6["lob"][0]["count"] == 1, r6["lob"])

    # presence_diff handling with multiple metas / phx_ref removal (direct injection)
    r7 = pg.evaluate("""async () => {
      const topic = 'realtime:frogjump-room-' + RB.code;
      const s = [...server.members(topic).keys()][0];
      server.deliver(s, { topic, event: 'presence_diff', payload: { joins: { zz: { metas: [{ id: 'zz', name: 'Old', joinedAt: 1, phx_ref: 'x1' }] } }, leaves: {} } });
      await sleep(20); const p1 = RB.players().map(p => p.name + (p.isHost ? '*' : ''));
      server.deliver(s, { topic, event: 'presence_diff', payload: { joins: {}, leaves: { zz: { metas: [{ phx_ref: 'x1' }] } } } });
      await sleep(20); const p2 = RB.players().map(p => p.name + (p.isHost ? '*' : ''));
      server.deliver(s, { topic, event: 'presence_state', payload: {} });
      await sleep(20); const p3 = RB.players().map(p => p.name);
      return { p1, p2, p3 };
    }""")
    check("diff join/leave by phx_ref, oldest becomes host", r7["p1"] == ["Old*", "Bert"] and r7["p2"] == ["Bert*"], r7)
    check("own presence kept locally after empty presence_state", r7["p3"] == ["Bert"], r7)

    # socket closes when no channels remain
    r8 = pg.evaluate("""async () => { RB.leave(); B.close(); await sleep(50); return true; }""")
    check("no page errors", not errors, errors)
    b.close()
srv.shutdown()
print("\nRESULT:", "ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
