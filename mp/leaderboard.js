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
//   profileCreate(payload)            -> {ok, code: "XXXX-XXXX", expires_in} | {ok:false, error}   (fj_profile_code_create)
//   profileRedeem(code)               -> {ok, device, payload} | {ok:false, error}                 (fj_profile_code_redeem)
//   rename(name)                      -> {ok, scores, rating} | {ok:false, error}   own online entries + Elo rows get the new name (fj_rename_player)
//   setDevice(id)                     -> adopt the device id of another installation (profile transfer); false if invalid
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

  // shared by the Bestenliste and the end-of-round screen
  const TIERS = [[1300, "👑", "Meister"], [1200, "💎", "Diamant"], [1100, "🥇", "Gold"], [1000, "🥈", "Silber"], [-1e9, "🥉", "Bronze"]];
  const BADGES = {
    first_win: ["🏆", "Erster Sieg"], streak3: ["🔥", "3 Siege in Folge"], giant: ["🗡️", "Riesentöter"],
    regular10: ["📅", "Stammgast (10 Runden)"], bigwin: ["🎉", "Sieg gegen 5+ Gegner"],
    ghostmaster: ["👻", "Geister-Meister (3 Treffer)"], glutton: ["🔵", "Vielfraß (5 Punkte gefressen)"], champion: ["👑", "Saison-Champion"],
  };
  const PLACED = 5;   // rounds until a player appears in the season list

  window.FJBoard = {
    tier: (rating, rounds) => rounds != null && rounds < PLACED ? { icon: "🐣", name: "Neuling", placed: false }
      : (t => ({ icon: t[1], name: t[2], placed: true }))(TIERS.find(t => rating >= t[0])),
    badge: id => BADGES[id] || ["🏅", id],
    PLACED,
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
    // multiplayer rating (Elo), seasons, badges (supabase/migrations/*_mp_rating.sql)
    mpSubmit: o => rpc("fj_mp_submit", { p_rid: o.rid, p_device: device(), p_sid: o.sid, p_name: o.name,
      p_order: o.order, p_stats: o.stats || {}, p_duration: Math.round(o.duration || 0) }),
    mpFinalize: rid => rpc("fj_mp_finalize", { p_rid: rid }),
    mpBoard: () => rpc("fj_mp_leaderboard", { p_device: device() }),
    mpProfile: () => rpc("fj_mp_profile", { p_device: device() }),
    // move the profile to another device (supabase/migrations/*_profile_transfer.sql, docs/profil.md)
    profileCreate: payload => rpc("fj_profile_code_create", { p_device: device(), p_payload: payload }),
    profileRedeem: code => rpc("fj_profile_code_redeem", { p_code: String(code || ""), p_device: device() }),
    rename: name => rpc("fj_rename_player", { p_device: device(), p_name: name }),
    setDevice: id => {
      if (typeof id !== "string" || !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(id)) return false;
      try { localStorage.setItem(KEY, JSON.stringify(id)); return true; } catch (e) { return false; }
    },
    feedback: f => rpc("fj_submit_feedback", {
      p_kind: f.kind, p_message: f.message, p_version: f.version || "",
      p_platform: f.platform || "", p_client: f.client || "", p_device: device(),
    }),
  };
})();
