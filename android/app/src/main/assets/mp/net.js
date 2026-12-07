/*
 * mp/net.js - window.FJNet: network layer for Frog Jump multiplayer.
 *
 * No game knowledge, no external libraries. Spec: docs/mp-contract.md, section 2.
 *
 * Transports (same internal channel interface, see "Channel interface" below):
 *   "local"    BroadcastChannel between tabs of the same browser (dev/tests). Presence is emulated with
 *              heartbeats (1 s) and timeouts (4 s). Note: browsers throttle timers in long-hidden tabs, so a
 *              tab that stays in the background for minutes may drop out of presence. Dev use only.
 *   "supabase" Supabase Realtime over a raw WebSocket (Phoenix channel protocol, vsn 1.0.0, JSON objects).
 *
 * Supabase protocol details used here. Written from knowledge of realtime-js / the Realtime server,
 * NOT tested against a real server (no network in the build environment). Items marked [ASSUMPTION]
 * should be checked once a project URL + anon key exist:
 *   - URL: <supabaseUrl with http->ws>/realtime/v1/websocket?apikey=<anon>&vsn=1.0.0
 *   - Frames are JSON objects {topic, event, payload, ref, join_ref} (join_ref is what phoenix.js v1
 *     serializer sends; the server tolerates it). [ASSUMPTION: server accepts join_ref as string]
 *   - Topic "realtime:<channel>".
 *   - phx_join payload: {config:{broadcast:{self:false, ack:false}, presence:{key:<net.id>, enabled:true},
 *     postgres_changes:[], private:false}, access_token:<anon> (only for legacy JWT anon keys)}. [ASSUMPTION: "enabled:true" is accepted
 *     (newer servers use it to switch presence on; older ones ignore it)]
 *   - Join reply: event "phx_reply", same ref, payload {status:"ok"|"error", response:{...}}.
 *   - Presence: client sends event "presence" with {type:"presence", event:"track", payload:meta}
 *     and {type:"presence", event:"untrack"}. Server sends "presence_state" ({key:{metas:[...]}}) after join
 *     and "presence_diff" ({joins:{key:{metas}}, leaves:{key:{metas}}}); metas carry "phx_ref".
 *     [ASSUMPTION: presence_state is sent after every (re)join, also when empty; we fall back to a 1.5 s
 *     timer if it does not arrive. ASSUMPTION: own presence is echoed back in diffs; we tolerate both.]
 *   - Broadcast: client and server use event "broadcast" with {type:"broadcast", event, payload};
 *     broadcast.self=false means the server does not echo to the sender (we also filter by fromId).
 *   - Heartbeat: topic "phoenix", event "heartbeat", payload {} every 25 s; a missing reply by the next
 *     heartbeat closes the socket and triggers a reconnect.
 *   - Server events "phx_error" / "phx_close" on a channel trigger a rejoin; "system" errors are logged.
 *   - Reconnect: backoff 1 s, 2 s, 5 s, 10 s (+-20 % jitter), then rejoin all channels and re-track presence.
 *   - Realtime "public access" must be allowed in the Supabase project (private:false, anon key only, no
 *     RLS policies on realtime.messages needed). [ASSUMPTION: default project settings allow this]
 *   - Server-side rate limits (messages/s, presence events/s) were not checked; we stay at ~15 msg/s.
 *
 * Testing hooks (not part of the contract): FJNet.create({..., WebSocketImpl, timing:{...}}).
 */
(function () {
  "use strict";
  if (typeof window === "undefined") return;

  var CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  var MAX = 10;
  var LOBBY = "frogjump-lobby";
  var ROOM_PREFIX = "frogjump-room-";
  // { i: rank icon (max 4 chars), t: title (max 20 chars) } or null; peers' values are plain text, never HTML
  function cleanBadge(b) {
    if (!b || typeof b !== "object") return null;
    var i = typeof b.i === "string" ? Array.from(b.i).slice(0, 4).join("") : "";
    var t = typeof b.t === "string" ? b.t.replace(/[\u0000-\u001f<>]/g, "").slice(0, 20) : "";
    var h = typeof b.h === "string" && /^[a-z]{2,12}$/.test(b.h) ? b.h : "";   // hat id (wardrobe)
    var p = typeof b.p === "string" && /^[a-z]{2,12}$/.test(b.p) ? b.p : "";   // pattern id (wardrobe)
    return i || t || h || p ? { i: i, t: t, h: h, p: p } : null;
  }
  var RESERVED = { players: 1, host: 1, connection: 1, _b: 1 };
  // Events where only the newest message matters: excess messages are coalesced (the latest one is
  // always sent eventually). All other events are queued in order (bounded queue).
  var COALESCE_DEFAULT = ["snap", "ghost", "progress", "settings", "buzzed", "frog"];
  // Events that never wait for the rate limit (rare, but a player notices any delay). They may borrow
  // up to PRIO_DEBT tokens and take all pending messages along in the same bundle.
  var PRIO = { act: 1, buzzed: 1, end: 1, start: 1, pop: 1, ate: 1, ach: 1 };
  var PRIO_DEBT = 3;
  // Supabase counts every message sent AND every delivery ("an event is a WebSocket message delivered
  // to, or sent from a client"); the free plan allows 100 per second for the whole project. One
  // broadcast in a room of n players therefore costs n events. Rooms aim at ROOM_EVENT_BUDGET.
  var ROOM_EVENT_BUDGET = 70;
  var BUNDLE = "_b";       // several messages of one sender in one broadcast: { f, d: [[event, payload], ...] }

  var DEFAULT_TIMING = {
    localHeartbeat: 1000, localTimeout: 4000, localReady: 300,
    joinTimeout: 3000,     // joinRoom: wait this long for any member presence -> "notfound"
    settle: 300,           // extra wait to collect all presences / detect join races
    probe: 500,            // createRoom: wait for presence in a candidate room channel
    syncFallback: 1500,    // supabase: assume synced if presence_state does not arrive
    rate: 15, burst: 15, maxQueue: 60,
    heartbeat: 25000, joinReplyTimeout: 10000, rejoinDelay: 3000,
    backoff: [1000, 2000, 5000, 10000]
  };

  // ---------- helpers ----------
  function randInt(n) {
    try {
      var a = new Uint32Array(1);
      window.crypto.getRandomValues(a);
      return a[0] % n;
    } catch (e) {
      return Math.floor(Math.random() * n);
    }
  }
  function randId() {
    var c = "abcdefghijklmnopqrstuvwxyz0123456789", s = "";
    for (var i = 0; i < 12; i++) s += c[randInt(c.length)];
    return s;
  }
  function genCode() {
    var s = "";
    for (var i = 0; i < 4; i++) s += CODE_CHARS[randInt(CODE_CHARS.length)];
    return s;
  }
  function str(x, max) { return String(x == null ? "" : x).slice(0, max); }
  function num(x) { x = Number(x); return isFinite(x) ? x : 0; }
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  function safe(fn, a, b) {
    try { fn(a, b); } catch (e) { if (window.console) console.error("[FJNet] listener error", e); }
  }
  function err(code, msg) { var e = new Error(msg || code); e.code = code; return e; }
  function mergeTiming(t) {
    var o = {}, k;
    for (k in DEFAULT_TIMING) o[k] = DEFAULT_TIMING[k];
    if (t) for (k in t) o[k] = t[k];
    return o;
  }
  function countOthers(ch, me) {
    var p = ch.presence(), n = 0;
    for (var k in p) if (k !== me) n++;
    return n;
  }
  function waitOthers(ch, me, ms) {
    var end = Date.now() + ms;
    return new Promise(function (res) {
      (function poll() {
        if (countOthers(ch, me) > 0) return res(true);
        if (Date.now() >= end) return res(false);
        setTimeout(poll, 50);
      })();
    });
  }

  /*
   * Channel interface (both transports):
   *   ch.join() -> Promise          ch.synced() -> Promise (initial presence collected)
   *   ch.track(meta) / ch.untrack() ch.presence() -> {key: meta}  (own key included while tracked)
   *   ch.send(event, payload)       ch.leave()
   *   ch.onPresence = fn()          ch.onBroadcast = fn(event, payload)   ch.onStatus = fn(connected)
   */

  // ---------- local transport (BroadcastChannel) ----------
  function LocalTransport(key, T) { this.key = key; this.T = T; }
  LocalTransport.prototype.channel = function (name) { return new LocalChannel(this, name); };
  LocalTransport.prototype.close = function () {};

  function LocalChannel(tr, name) {
    this.key = tr.key; this.T = tr.T; this.name = name;
    this.others = {}; this.meta = null; this.bc = null; this.timer = null; this._synced = null;
    this.onPresence = null; this.onBroadcast = null; this.onStatus = null;
  }
  LocalChannel.prototype._post = function (m) {
    if (!this.bc) return;
    try { this.bc.postMessage(m); } catch (e) { /* closed */ }
  };
  LocalChannel.prototype._changed = function () { if (this.onPresence) safe(this.onPresence); };
  LocalChannel.prototype.join = function () {
    var self = this;
    if (this.bc) return Promise.resolve();
    this.bc = new BroadcastChannel("fjnet:" + this.name);
    this.bc.onmessage = function (e) { self._msg(e.data); };
    this._post({ t: "hello", k: this.key });
    if (this.meta) this._post({ t: "hb", k: this.key, m: this.meta });
    this.timer = setInterval(function () { self._tick(); }, this.T.localHeartbeat);
    this._synced = sleep(this.T.localReady);
    return Promise.resolve();
  };
  LocalChannel.prototype.synced = function () { return this._synced || Promise.resolve(); };
  LocalChannel.prototype._msg = function (m) {
    if (!m || m.k === this.key) return;
    if (m.t === "hello") {
      if (this.meta) this._post({ t: "hb", k: this.key, m: this.meta });
    } else if (m.t === "hb") {
      var prev = this.others[m.k];
      this.others[m.k] = { meta: m.m, seen: Date.now() };
      if (!prev || JSON.stringify(prev.meta) !== JSON.stringify(m.m)) this._changed();
    } else if (m.t === "bye") {
      if (this.others[m.k]) { delete this.others[m.k]; this._changed(); }
    } else if (m.t === "bc") {
      if (this.onBroadcast) safe(this.onBroadcast, m.e, m.p);
    }
  };
  LocalChannel.prototype._tick = function () {
    if (this.meta) this._post({ t: "hb", k: this.key, m: this.meta });
    var now = Date.now(), changed = false;
    for (var k in this.others) {
      if (now - this.others[k].seen > this.T.localTimeout) { delete this.others[k]; changed = true; }
    }
    if (changed) this._changed();
  };
  LocalChannel.prototype.track = function (meta) {
    this.meta = meta;
    this._post({ t: "hb", k: this.key, m: meta });
    this._changed();
  };
  LocalChannel.prototype.untrack = function () {
    if (!this.meta) return;
    this.meta = null;
    this._post({ t: "bye", k: this.key });
    this._changed();
  };
  LocalChannel.prototype.presence = function () {
    var o = {};
    for (var k in this.others) o[k] = this.others[k].meta;
    if (this.meta) o[this.key] = this.meta;
    return o;
  };
  LocalChannel.prototype.send = function (event, payload) {
    this._post({ t: "bc", k: this.key, e: event, p: payload });
    return true;
  };
  LocalChannel.prototype.leave = function () {
    if (this.meta) this._post({ t: "bye", k: this.key });
    this.meta = null;
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
    if (this.bc) { try { this.bc.close(); } catch (e) {} }
    this.bc = null;
    this.others = {};
    this.onPresence = this.onBroadcast = this.onStatus = null;
  };

  // ---------- supabase transport (Phoenix over WebSocket) ----------
  function SupaTransport(key, url, anon, WS, T) {
    this.key = key; this.anon = anon; this.T = T;
    this.sock = new SupaSocket(url, WS, T);
  }
  SupaTransport.prototype.channel = function (name) { return new SupaChannel(this, name); };
  SupaTransport.prototype.close = function () { this.sock.close(); };

  function SupaSocket(url, WS, T) {
    this.url = url; this.WS = WS; this.T = T;
    this.ws = null; this.connected = false; this.channels = {}; this.refN = 0;
    this.hbTimer = null; this.hbRef = null; this.retry = 0; this.retryTimer = null; this.closed = false;
  }
  SupaSocket.prototype.ref = function () { return String(++this.refN); };
  SupaSocket.prototype.hasChannels = function () { for (var k in this.channels) return true; return false; };
  SupaSocket.prototype.add = function (ch) {
    this.channels[ch.topic] = ch;
    if (!this.ws && !this.retryTimer && !this.closed) this.connect();
  };
  SupaSocket.prototype.remove = function (ch) {
    if (this.channels[ch.topic] === ch) delete this.channels[ch.topic];
    if (!this.hasChannels()) this.disconnect(); // no idle connection
  };
  SupaSocket.prototype.connect = function () {
    var self = this, ws;
    try { ws = new this.WS(this.url); } catch (e) { this.scheduleReconnect(); return; }
    this.ws = ws;
    ws.onopen = function () {
      if (self.ws !== ws) return;
      self.connected = true; self.retry = 0; self.startHb();
      for (var k in self.channels) self.channels[k]._onOpen();
    };
    ws.onmessage = function (ev) { if (self.ws === ws) self.onMsg(ev.data); };
    ws.onclose = function () { if (self.ws === ws) self.lost(); };
    ws.onerror = function () { /* close follows */ };
  };
  SupaSocket.prototype.lost = function () {
    this.ws = null; this.connected = false; this.stopHb();
    for (var k in this.channels) this.channels[k]._onClose();
    if (!this.closed && this.hasChannels()) this.scheduleReconnect();
  };
  SupaSocket.prototype.scheduleReconnect = function () {
    var self = this, b = this.T.backoff;
    if (this.retryTimer || this.closed) return;
    var d = b[Math.min(this.retry, b.length - 1)] * (0.8 + 0.4 * Math.random());
    this.retry++;
    this.retryTimer = setTimeout(function () {
      self.retryTimer = null;
      if (!self.closed && !self.ws && self.hasChannels()) self.connect();
    }, d);
  };
  SupaSocket.prototype.startHb = function () {
    var self = this;
    this.stopHb();
    this.hbTimer = setInterval(function () {
      if (self.hbRef) { // previous heartbeat unanswered -> connection is dead
        var w = self.ws;
        self.hbRef = null;
        self.lost();
        try { w.close(); } catch (e) {}
        return;
      }
      self.hbRef = self.ref();
      self.push({ topic: "phoenix", event: "heartbeat", payload: {}, ref: self.hbRef });
    }, this.T.heartbeat);
  };
  SupaSocket.prototype.stopHb = function () {
    if (this.hbTimer) clearInterval(this.hbTimer);
    this.hbTimer = null; this.hbRef = null;
  };
  SupaSocket.prototype.push = function (msg) {
    if (!this.connected || !this.ws) return false;
    try { this.ws.send(JSON.stringify(msg)); return true; } catch (e) { return false; }
  };
  SupaSocket.prototype.onMsg = function (data) {
    var m;
    try { m = JSON.parse(data); } catch (e) { return; }
    if (!m || typeof m !== "object") return;
    if (m.topic === "phoenix") {
      if (m.ref != null && String(m.ref) === this.hbRef) this.hbRef = null;
      return;
    }
    var ch = this.channels[m.topic];
    if (ch) ch._onMsg(m);
  };
  SupaSocket.prototype.disconnect = function () {
    if (this.retryTimer) clearTimeout(this.retryTimer);
    this.retryTimer = null;
    this.stopHb();
    var w = this.ws;
    this.ws = null; this.connected = false;
    if (w) { try { w.close(1000); } catch (e) {} }
  };
  SupaSocket.prototype.close = function () { this.closed = true; this.disconnect(); };

  function SupaChannel(tr, name) {
    this.tr = tr; this.sock = tr.sock; this.key = tr.key; this.T = tr.T;
    this.topic = "realtime:" + name;
    this.state = {}; this.meta = null; this.joined = false; this.joinRef = null; this.wantJoin = false;
    this.everJoined = false; this._join = null; this._joinRes = null; this._joinRej = null;
    this._syncRes = null; this._synced = null; this.rejoinTimer = null;
    this.onPresence = null; this.onBroadcast = null; this.onStatus = null;
  }
  SupaChannel.prototype.join = function () {
    var self = this;
    if (this._join) return this._join;
    this.wantJoin = true;
    this._synced = new Promise(function (r) { self._syncRes = r; });
    this._join = new Promise(function (res, rej) {
      self._joinRes = res; self._joinRej = rej;
      setTimeout(function () {
        if (self._joinRej) { self._joinRej(err("network", "join timeout")); self._joinRes = self._joinRej = null; }
      }, self.T.joinReplyTimeout);
    });
    this.sock.add(this);
    if (this.sock.connected) this._sendJoin();
    return this._join;
  };
  SupaChannel.prototype.synced = function () {
    var self = this, s = this._synced || Promise.resolve();
    return Promise.race([s, sleep(this.T.syncFallback)]).then(function () {
      if (self._syncRes) { self._syncRes(); self._syncRes = null; }
    });
  };
  SupaChannel.prototype._sendJoin = function () {
    this.joinRef = this.sock.ref();
    var payload = {
      config: {
        broadcast: { self: false, ack: false },
        presence: { key: this.key, enabled: true },
        postgres_changes: [],
        "private": false
      }
    };
    // Only a legacy anon key is a JWT and may be sent as access_token. New publishable keys
    // (sb_publishable_...) are not JWTs; without access_token the server uses the apikey.
    if (/^eyJ/.test(this.tr.anon || "")) payload.access_token = this.tr.anon;
    this.sock.push({ topic: this.topic, event: "phx_join", ref: this.joinRef, join_ref: this.joinRef, payload: payload });
  };
  SupaChannel.prototype._rejoinLater = function (ms) {
    var self = this;
    if (this.rejoinTimer || !this.wantJoin) return;
    this.rejoinTimer = setTimeout(function () {
      self.rejoinTimer = null;
      if (self.wantJoin && !self.joined && self.sock.connected) self._sendJoin();
    }, ms);
  };
  SupaChannel.prototype._onOpen = function () { if (this.wantJoin) this._sendJoin(); };
  SupaChannel.prototype._onClose = function () {
    var was = this.joined;
    this.joined = false;
    if (was && this.onStatus) safe(this.onStatus, false);
  };
  SupaChannel.prototype._fire = function () { if (this.onPresence) safe(this.onPresence); };
  SupaChannel.prototype._pushPresence = function (ev) {
    var p = { type: "presence", event: ev };
    if (ev === "track") p.payload = this.meta;
    this.sock.push({ topic: this.topic, event: "presence", payload: p, ref: this.sock.ref(), join_ref: this.joinRef });
  };
  SupaChannel.prototype._onMsg = function (m) {
    var p = m.payload || {}, k, i;
    switch (m.event) {
      case "phx_reply":
        if (m.ref != null && String(m.ref) === this.joinRef && !this.joined) {
          if (p.status === "ok") {
            this.joined = true; this.everJoined = true;
            if (this._joinRes) { this._joinRes(); this._joinRes = this._joinRej = null; }
            if (this.meta) this._pushPresence("track");
            if (this.onStatus) safe(this.onStatus, true);
          } else {
            var reason = (p.response && (p.response.reason || p.response.message)) || p.status || "error";
            if (window.console) console.warn("[FJNet] join refused:", this.topic, reason);
            if (this._joinRej && !this.everJoined) {
              this._joinRej(err("network", "join refused: " + reason));
              this._joinRes = this._joinRej = null;
            } else {
              this._rejoinLater(this.T.rejoinDelay);
            }
          }
        } else if (p.status && p.status !== "ok" && window.console) {
          console.warn("[FJNet] reply error", this.topic, p.response);
        }
        break;
      case "presence_state":
        this.state = {};
        for (k in p) if (p[k] && p[k].metas) this.state[k] = p[k].metas.slice();
        if (this._syncRes) { this._syncRes(); this._syncRes = null; }
        this._fire();
        break;
      case "presence_diff":
        var joins = p.joins || {}, leaves = p.leaves || {};
        for (k in joins) {
          var add = (joins[k] && joins[k].metas) || [];
          var refs = {};
          for (i = 0; i < add.length; i++) refs[add[i].phx_ref] = 1;
          var cur = (this.state[k] || []).filter(function (x) { return !refs[x.phx_ref]; });
          this.state[k] = cur.concat(add);
        }
        for (k in leaves) {
          var rm = {}, lm = (leaves[k] && leaves[k].metas) || [];
          for (i = 0; i < lm.length; i++) rm[lm[i].phx_ref] = 1;
          var rest = (this.state[k] || []).filter(function (x) { return !rm[x.phx_ref]; });
          if (rest.length) this.state[k] = rest; else delete this.state[k];
        }
        this._fire();
        break;
      case "broadcast":
        if (p && p.event != null && this.onBroadcast) safe(this.onBroadcast, p.event, p.payload);
        break;
      case "phx_error":
      case "phx_close":
        if (m.join_ref != null && this.joinRef && String(m.join_ref) !== this.joinRef) break;
        this._onClose();
        if (this.wantJoin && this.sock.connected) this._rejoinLater(1000);
        break;
      case "system":
        if (p.status === "error" && window.console) console.warn("[FJNet] system:", p.message || p);
        break;
    }
  };
  SupaChannel.prototype.track = function (meta) {
    this.meta = meta;
    if (this.joined) this._pushPresence("track");
    this._fire();
  };
  SupaChannel.prototype.untrack = function () {
    if (!this.meta) return;
    this.meta = null;
    if (this.joined) this._pushPresence("untrack");
    this._fire();
  };
  SupaChannel.prototype.presence = function () {
    var o = {};
    for (var k in this.state) {
      if (k === this.key) continue; // own entry comes from the local copy
      var ms = this.state[k];
      if (ms && ms.length) o[k] = ms[ms.length - 1];
    }
    if (this.meta) o[this.key] = this.meta;
    return o;
  };
  SupaChannel.prototype.send = function (event, payload) {
    if (!this.joined) return false;
    return this.sock.push({
      topic: this.topic, event: "broadcast", ref: this.sock.ref(), join_ref: this.joinRef,
      payload: { type: "broadcast", event: event, payload: payload }
    });
  };
  SupaChannel.prototype.leave = function () {
    this.wantJoin = false;
    if (this.rejoinTimer) clearTimeout(this.rejoinTimer);
    this.rejoinTimer = null;
    if (this.joined) {
      if (this.meta) this._pushPresence("untrack");
      this.sock.push({ topic: this.topic, event: "phx_leave", payload: {}, ref: this.sock.ref(), join_ref: this.joinRef });
    }
    this.joined = false; this.meta = null; this.state = {};
    if (this._joinRej) { this._joinRej(err("network", "left")); this._joinRes = this._joinRej = null; }
    this.onPresence = this.onBroadcast = this.onStatus = null;
    this.sock.remove(this);
  };

  // ---------- outgoing rate limit ----------
  // Token bucket (rate/s, burst). When empty: coalescable events keep only their newest pending message
  // (at the position of the first pending one); other events queue in order, and beyond maxQueue the
  // oldest non-coalescable message is dropped. The newest message of a coalescable event is never dropped.
  function RateLimiter(T, coalesce, sendFn) {
    this.rate = T.rate; this.burst = T.burst; this.maxQueue = T.maxQueue;
    this.tokens = T.burst; this.last = Date.now(); this.queue = []; this.timer = null;
    this.co = {}; for (var i = 0; i < coalesce.length; i++) this.co[coalesce[i]] = 1;
    this.sendFn = sendFn;
  }
  RateLimiter.prototype.refill = function () {
    var now = Date.now();
    this.tokens = Math.min(this.burst, this.tokens + (now - this.last) * this.rate / 1000);
    this.last = now;
  };
  RateLimiter.prototype.setRate = function (rate) {
    this.refill();
    this.rate = Math.max(0.3, Math.min(30, rate));
    this.burst = Math.max(1.5, Math.min(4, this.rate));
    this.tokens = Math.min(this.tokens, this.burst);
    if (this.queue.length) { if (this.timer) { clearTimeout(this.timer); this.timer = null; } this.schedule(); }
  };
  RateLimiter.prototype.send = function (e, env) {
    this.refill();
    if (!this.queue.length && this.tokens >= 1) { this.tokens--; this.sent = (this.sent || 0) + 1; this.sendFn(e, env); return; }
    if (PRIO[e] && this.tokens > -PRIO_DEBT) {
      // important: send now, together with everything that is waiting
      this.tokens--;
      var all = this.queue.splice(0); all.push({ e: e, env: env });
      this.out(all);
      return;
    }
    var i;
    if (this.co[e]) {
      for (i = 0; i < this.queue.length; i++) if (this.queue[i].e === e) { this.queue[i].env = env; break; }
      if (i === this.queue.length) this.queue.push({ e: e, env: env });
    } else {
      this.queue.push({ e: e, env: env });
      if (this.queue.length > this.maxQueue) {
        for (i = 0; i < this.queue.length; i++) if (!this.co[this.queue[i].e]) { this.queue.splice(i, 1); break; }
      }
    }
    this.schedule();
  };
  RateLimiter.prototype.schedule = function () {
    var self = this;
    if (this.timer) return;
    var wait = this.tokens >= 1 ? 0 : (1 - this.tokens) * 1000 / this.rate;
    this.timer = setTimeout(function () { self.timer = null; self.flush(); }, Math.max(16, Math.ceil(wait)));
  };
  // one token sends everything that is waiting (up to 12 messages) as one bundle
  RateLimiter.prototype.flush = function () {
    this.refill();
    while (this.tokens >= 1 && this.queue.length) {
      this.tokens--;
      this.out(this.queue.splice(0, 12));
    }
    if (this.queue.length) this.schedule();
  };
  RateLimiter.prototype.out = function (items) {
    this.sent = (this.sent || 0) + 1;
    if (items.length === 1) { this.sendFn(items[0].e, items[0].env); return; }
    var f = items[0].env.f, d = [];
    for (var i = 0; i < items.length; i++) d.push([items[i].e, items[i].env.d]);
    this.sendFn(BUNDLE, { f: f, d: d });
  };
  RateLimiter.prototype.stop = function () {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null; this.queue = [];
  };

  // ---------- Room ----------
  function Room(net, code, ch, info, joinedAt) {
    var self = this;
    this.net = net; this.code = code; this.name = info.name; this["public"] = !!info.pub;
    this.status = info.status || "waiting";
    this._ch = ch; this._joinedAt = joinedAt; this._ls = {}; this._closed = false;
    this._wasHost = false; this._init = false; this._lastPlayers = null;
    this._lobby = null; this._lastLobby = null;
    this._rate = new RateLimiter(net.T, net.coalesce, function (e, env) { if (!self._closed) ch.send(e, env); });
  }
  Room.prototype._start = function () {
    var self = this, ch = this._ch;
    ch.onPresence = function () { self._update(); };
    ch.onBroadcast = function (e, env) {
      if (self._closed || !env || typeof env !== "object") return;
      if (env.f === self.net.id) return; // never deliver own messages
      var from = str(env.f, 40);
      if (e === BUNDLE) {
        if (!Array.isArray(env.d)) return;
        for (var i = 0; i < env.d.length && i < 20; i++) {
          var it = env.d[i];
          if (Array.isArray(it) && typeof it[0] === "string" && !RESERVED[it[0]]) self._emit(it[0], it[1], from);
        }
        return;
      }
      if (RESERVED[e]) return;
      self._emit(e, env.d, from);
    };
    ch.onStatus = function (ok) { self._emit("connection", { connected: ok }); };
    this._track();
    this._update();
    this._init = true;
  };
  Room.prototype._meta = function () {
    return { id: this.net.id, name: this.net.name, joinedAt: this._joinedAt, color: this.net.color, badge: this.net.badge,
             rname: this.name, pub: this["public"], status: this.status };
  };
  Room.prototype._track = function () { if (!this._closed) this._ch.track(this._meta()); };
  Room.prototype._list = function () {
    var p = this._ch.presence(), out = [];
    for (var k in p) {
      var m = p[k] || {};
      out.push({ id: str(m.id || k, 40), name: str(m.name, 24), joinedAt: num(m.joinedAt),
                 color: Math.max(-1, Math.min(31, Math.floor(num(m.color, -1)))), badge: cleanBadge(m.badge),
                 _status: m.status, _rname: m.rname });
    }
    out.sort(function (a, b) { return a.joinedAt - b.joinedAt || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0); });
    return out;
  };
  Room.prototype.players = function () {
    return this._list().map(function (p, i) { return { id: p.id, name: p.name, isHost: i === 0, joinedAt: p.joinedAt, color: p.color, badge: p.badge }; });
  };
  Room.prototype.isHost = function () {
    var l = this._list();
    return !this._closed && l.length > 0 && l[0].id === this.net.id;
  };
  Room.prototype._update = function () {
    if (this._closed) return;
    var list = this._list(), players = this.players();
    // until the app shares the budget itself: equal share for everybody
    if (!this._rateByApp) this._rate.setRate(Math.min(15, ROOM_EVENT_BUDGET / Math.pow(Math.max(1, list.length), 2)));
    var j = JSON.stringify(players);
    if (j !== this._lastPlayers) { this._lastPlayers = j; this._emit("players", players); }
    var host = list[0], amHost = !!host && host.id === this.net.id;
    if (host && !amHost) {
      if (host._status === "waiting" || host._status === "running") this.status = host._status;
      if (host._rname) this.name = str(host._rname, 24);
    }
    if (amHost && !this._wasHost) {
      this._wasHost = true;
      this._track(); // publish status/name copy as the new authority
      if (this._init) this._emit("host");
    } else if (!amHost && this._wasHost) {
      this._wasHost = false;
      this._stopLobby();
    }
    if (amHost) this._syncLobby(list.length);
  };
  Room.prototype._syncLobby = function (count) {
    if (!this["public"] || this._closed) return;
    if (count == null) count = this._list().length;
    if (!this._lobby) this._lobby = this.net._acquireLobby();
    var meta = { code: this.code, name: this.name, hostName: this.net.name, count: count, max: MAX,
                 status: this.status, "public": true, since: this._joinedAt };
    var j = JSON.stringify(meta);
    if (j === this._lastLobby) return;
    this._lastLobby = j;
    this._lobby.ch.track(meta);
  };
  Room.prototype._stopLobby = function () {
    if (!this._lobby) return;
    this._lobby.ch.untrack();
    this.net._releaseLobby(this._lobby);
    this._lobby = null; this._lastLobby = null;
  };
  Room.prototype._emit = function (event, a, b) {
    var l = this._ls[event];
    if (!l) return;
    l = l.slice();
    for (var i = 0; i < l.length; i++) safe(l[i], a, b);
  };
  Room.prototype.on = function (event, cb) {
    var self = this;
    (this._ls[event] = this._ls[event] || []).push(cb);
    return function () {
      var l = self._ls[event], i = l ? l.indexOf(cb) : -1;
      if (i >= 0) l.splice(i, 1);
    };
  };
  Room.prototype.send = function (event, payload) {
    if (this._closed || RESERVED[event]) return false;
    this._rate.send(String(event), { f: this.net.id, d: payload === undefined ? null : payload });
    return true;
  };
  // messages per second this client may send (the app shares ROOM_EVENT_BUDGET / players among the players)
  Room.prototype.setRate = function (rate) { if (!this._closed && isFinite(rate)) { this._rateByApp = true; this._rate.setRate(rate); } };
  Room.prototype.sentCount = function () { return this._rate.sent || 0; };   // broadcasts so far (tests)
  Room.prototype.budget = function () { return ROOM_EVENT_BUDGET / Math.max(1, this._list().length); };
  Room.prototype.setStatus = function (status) {
    if (status !== "waiting" && status !== "running") return false;
    if (!this.isHost()) return false;
    this.status = status;
    this._track();
    this._syncLobby();
    return true;
  };
  Room.prototype.leave = function () {
    if (this._closed) return;
    this._stopLobby();
    this._closed = true;
    this._rate.stop();
    this._ch.untrack();
    this._ch.leave();
    this._ls = {};
    if (this.net._room === this) this.net._room = null;
  };

  // ---------- Net ----------
  var nets = [];

  function Net(transport, id, T, coalesce) {
    this.id = id; this.name = "Spieler"; this.color = -1; this.badge = null; this.transport = transport; this.T = T;
    this.coalesce = coalesce; this._lobbyObj = null; this._room = null; this._closed = false;
  }
  Net.prototype.setName = function (name) {
    this.name = str(name, 24).trim() || "Spieler";
    var r = this._room;
    if (r && !r._closed) { r._track(); if (r.isHost()) r._syncLobby(); }
  };
  // frog colour (index into the palette of mp/ui.js, -1 = none yet); published with the presence like the name
  Net.prototype.setColor = function (c) {
    c = Math.floor(Number(c));
    this.color = isFinite(c) && c >= 0 && c < 32 ? c : -1;
    var r = this._room;
    if (r && !r._closed) r._track();
  };
  // frog rank icon + chosen title + hat ({ i, t, h }, achievements stage 2, wardrobe); published with the presence like the name
  Net.prototype.setBadge = function (b) {
    b = cleanBadge(b);
    if (JSON.stringify(b) === JSON.stringify(this.badge)) return;
    this.badge = b;
    var r = this._room;
    if (r && !r._closed) r._track();
  };
  Net.prototype._acquireLobby = function () {
    if (!this._lobbyObj) {
      var ch = this.transport.channel(LOBBY);
      var L = { ch: ch, refs: 0, listeners: [] };
      ch.onPresence = function () { L.listeners.slice().forEach(function (f) { f(); }); };
      L.ready = ch.join().then(function () { return ch.synced(); });
      L.ready.catch(function () {});
      this._lobbyObj = L;
    }
    this._lobbyObj.refs++;
    return this._lobbyObj;
  };
  Net.prototype._releaseLobby = function (L) {
    L.refs--;
    if (L.refs <= 0) {
      L.ch.leave();
      if (this._lobbyObj === L) this._lobbyObj = null;
    }
  };
  Net.prototype._lobbyRooms = function (L) {
    var p = L.ch.presence(), byCode = {}, k;
    for (k in p) {
      var m = p[k];
      if (!m || !m.code || m["public"] !== true) continue;
      var r = { code: str(m.code, 4), name: str(m.name, 24), hostName: str(m.hostName, 24),
                count: Math.max(0, Math.min(99, Math.floor(num(m.count)))), max: MAX,
                status: m.status === "running" ? "running" : "waiting", "public": true, _since: num(m.since) };
      var prev = byCode[r.code];
      if (!prev || r._since > prev._since) byCode[r.code] = r; // during host migration keep the newest
    }
    var out = [];
    for (k in byCode) { delete byCode[k]._since; out.push(byCode[k]); }
    out.sort(function (a, b) {
      return (a.status === b.status ? 0 : a.status === "waiting" ? -1 : 1) ||
             a.name.localeCompare(b.name) || (a.code < b.code ? -1 : 1);
    });
    return out;
  };
  Net.prototype.watchLobby = function (cb) {
    var self = this, L = this._acquireLobby(), last = null, active = true;
    function emit() {
      if (!active) return;
      var rooms = self._lobbyRooms(L), j = JSON.stringify(rooms);
      if (j !== last) { last = j; safe(cb, rooms); }
    }
    L.listeners.push(emit);
    L.ready.then(emit, emit);
    return function () {
      if (!active) return;
      active = false;
      var i = L.listeners.indexOf(emit);
      if (i >= 0) L.listeners.splice(i, 1);
      self._releaseLobby(L);
    };
  };
  Net.prototype.createRoom = function (opts) {
    var self = this;
    opts = opts || {};
    if (this._closed) return Promise.reject(err("network", "closed"));
    if (this._room) this._room.leave();
    var L = this._acquireLobby();
    return L.ready.catch(function () {}).then(function () {
      var taken = {};
      self._lobbyRooms(L).forEach(function (r) { taken[r.code] = 1; });
      var tries = 0;
      function attempt() {
        var code;
        do { code = genCode(); } while (taken[code] && tries++ < 50);
        taken[code] = 1;
        var ch = self.transport.channel(ROOM_PREFIX + code);
        return ch.join().then(function () { return ch.synced(); })
          .then(function () { return waitOthers(ch, self.id, self.T.probe); })
          .then(function (busy) {
            if (busy) {
              ch.leave();
              if (++tries > 8) throw err("network", "no free room code");
              return attempt();
            }
            return { code: code, ch: ch };
          }, function (e) { ch.leave(); throw e; });
      }
      return attempt();
    }).then(function (res) {
      self._releaseLobby(L);
      var name = str(opts.name, 24).trim() || ("Raum " + res.code);
      var room = new Room(self, res.code, res.ch, { name: name, pub: !!opts["public"], status: "waiting" }, Date.now());
      self._room = room;
      room._start();
      return room;
    }, function (e) {
      self._releaseLobby(L);
      throw e;
    });
  };
  Net.prototype.joinRoom = function (code) {
    var self = this, T = this.T;
    code = String(code == null ? "" : code).trim().toUpperCase();
    if (code.length !== 4 || code.split("").some(function (c) { return CODE_CHARS.indexOf(c) < 0; })) {
      return Promise.reject(err("notfound", "invalid room code"));
    }
    if (this._closed) return Promise.reject(err("network", "closed"));
    if (this._room && this._room.code === code && !this._room._closed) return Promise.resolve(this._room);
    if (this._room) this._room.leave();
    var ch = this.transport.channel(ROOM_PREFIX + code), room = null;
    return ch.join().then(function () { return ch.synced(); })
      .then(function () { return waitOthers(ch, self.id, T.joinTimeout); })
      .then(function (found) {
        if (!found) throw err("notfound", "room not found");
        return sleep(T.settle);
      })
      .then(function () {
        var tmp = new Room(self, code, ch, { name: "", pub: false }, 0);
        var list = tmp._list().filter(function (p) { return p.id !== self.id; });
        if (!list.length) throw err("notfound", "room not found");
        if (list.length >= MAX) throw err("full", "room is full");
        var host = list[0];
        if (host._status === "running") throw err("running", "game already running");
        var maxJ = 0;
        list.forEach(function (p) { if (p.joinedAt > maxJ) maxJ = p.joinedAt; });
        // Newcomer is always youngest, even if this device's clock is behind.
        var joinedAt = Math.max(Date.now(), maxJ + 1);
        var hostMeta = ch.presence()[host.id] || {};
        room = new Room(self, code, ch, { name: str(host._rname, 24) || ("Raum " + code),
                                          pub: hostMeta.pub === true, status: "waiting" }, joinedAt);
        self._room = room;
        room._start();
        return sleep(T.settle);
      })
      .then(function () {
        // Race: several players joined a 9/10 room at once -> the youngest ones back out.
        var idx = room.players().map(function (p) { return p.id; }).indexOf(self.id);
        if (idx >= MAX) { room.leave(); room = null; throw err("full", "room is full"); }
        return room;
      })
      .catch(function (e) {
        if (room) room.leave(); else ch.leave();
        if (!e.code) e.code = "network";
        throw e;
      });
  };
  Net.prototype.close = function () {
    if (this._closed) return;
    if (this._room) this._room.leave();
    if (this._lobbyObj) { this._lobbyObj.ch.leave(); this._lobbyObj = null; }
    this._closed = true;
    try { this.transport.close(); } catch (e) {}
    var i = nets.indexOf(this);
    if (i >= 0) nets.splice(i, 1);
  };

  window.addEventListener("pagehide", function () {
    nets.slice().forEach(function (n) { n.close(); });
  });

  function toWsUrl(supabaseUrl, key) {
    var u = String(supabaseUrl).trim().replace(/\/+$/, "");
    if (/^https:/i.test(u)) u = "wss:" + u.slice(6);
    else if (/^http:/i.test(u)) u = "ws:" + u.slice(5);
    else if (!/^wss?:/i.test(u)) u = "wss://" + u;
    return u + "/realtime/v1/websocket?apikey=" + encodeURIComponent(key) + "&vsn=1.0.0";
  }

  window.FJNet = {
    version: 1,
    MAX_PLAYERS: MAX,
    create: function (opts) {
      opts = opts || {};
      var kind = opts.transport || "auto";
      var url = opts.supabaseUrl, key = opts.supabaseAnonKey;
      if (kind === "auto") kind = url && key ? "supabase" : null;
      if (!kind) return null;
      var T = mergeTiming(opts.timing), id = randId(), tr;
      try {
        if (kind === "local") {
          if (typeof BroadcastChannel === "undefined") return null;
          tr = new LocalTransport(id, T);
        } else if (kind === "supabase") {
          var WS = opts.WebSocketImpl || window.WebSocket;
          if (!url || !key || !WS) return null;
          tr = new SupaTransport(id, toWsUrl(url, key), key, WS, T);
        } else {
          return null;
        }
      } catch (e) {
        return null;
      }
      var net = new Net(tr, id, T, opts.coalesce || COALESCE_DEFAULT);
      nets.push(net);
      return net;
    },
    _wsUrl: toWsUrl
  };
})();
