// Frog Jump online leaderboard: thin client for the Supabase functions in
// supabase/migrations/*_leaderboard.sql (fj_submit_score, fj_leaderboard, fj_champions, fj_report_score).
// No library; plain fetch against PostgREST. Nothing is sent until the player ticks
// "Online eintragen" or opens one of the online tabs of the Bestenliste.
//
// window.FJBoard
//   available()                       -> true when a Supabase project is configured
//   device()                          -> random id of this installation (localStorage)
//   submit({name, score, level, mode, won, duration}) -> {ok, id} | {ok:false, error}
//   board(mode, period, {anon})       -> {rows:[{rank,id,name,score,level,won,at,me}], mine}
//   champions(mode)                   -> {yesterday, last_week, all_time} (each {name, score, level} or null)
//   report(id)                        -> {ok}
//   feedback({kind, message, version, platform, client}) -> {ok} | {ok:false, error}   (write-only, fj_submit_feedback)
// Tests can replace window.FJBoard before the game uses it (see tools/test/board.py).
(function () {
  "use strict";
  if (window.FJBoard) return;                       // a test double is already installed
  const cfg = window.FJ_CONFIG || {};
  const KEY = "frogjump.device";

  function uuid() {
    if (window.crypto && crypto.randomUUID) { try { return crypto.randomUUID(); } catch (e) {} }
    const b = new Uint8Array(16);
    (window.crypto || {}).getRandomValues ? crypto.getRandomValues(b) : b.forEach((_, i) => b[i] = Math.random() * 256 | 0);
    b[6] = (b[6] & 15) | 64; b[8] = (b[8] & 63) | 128;
    const h = [...b].map(x => x.toString(16).padStart(2, "0")).join("");
    return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
  }
  function device() {
    let d = null;
    try { d = JSON.parse(localStorage.getItem(KEY)); } catch (e) {}
    if (!d || !/^[0-9a-f-]{36}$/.test(d)) {
      d = uuid();
      try { localStorage.setItem(KEY, JSON.stringify(d)); } catch (e) {}
    }
    return d;
  }

  async function rpc(fn, args) {
    const key = cfg.supabaseAnonKey;
    const headers = { apikey: key, "Content-Type": "application/json" };
    if (/^eyJ/.test(key)) headers.Authorization = "Bearer " + key;   // legacy anon JWT; publishable keys go without
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), 8000);
    try {
      const r = await fetch(cfg.supabaseUrl.replace(/\/$/, "") + "/rest/v1/rpc/" + fn,
        { method: "POST", headers, body: JSON.stringify(args), signal: ctl.signal });
      if (!r.ok) throw new Error("http " + r.status);
      return await r.json();
    } finally { clearTimeout(t); }
  }

  window.FJBoard = {
    available: () => !!(cfg.supabaseUrl && cfg.supabaseAnonKey),
    device,
    submit: e => rpc("fj_submit_score", {
      p_name: e.name, p_score: e.score, p_level: e.level, p_mode: e.mode,
      p_won: !!e.won, p_duration: Math.round(e.duration), p_device: device(),
    }),
    // opts.anon: without the device id (side panel while playing: own rank not needed)
    board: (mode, period, opts) => rpc("fj_leaderboard", { p_mode: mode, p_period: period,
      p_device: opts && opts.anon ? null : device(), p_limit: 20 }),
    champions: mode => rpc("fj_champions", { p_mode: mode }),
    report: id => rpc("fj_report_score", { p_id: id, p_device: device() }),
    feedback: f => rpc("fj_submit_feedback", {
      p_kind: f.kind, p_message: f.message, p_version: f.version || "",
      p_platform: f.platform || "", p_client: f.client || "", p_device: device(),
    }),
  };
})();
