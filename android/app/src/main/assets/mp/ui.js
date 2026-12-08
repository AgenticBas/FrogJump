/* Frog Jump – multiplayer user interface and round flow.
   Uses only window.FJ (game core hooks, index.html) and window.FJNet (mp/net.js).
   See docs/mp-contract.md, section 3, for the game messages defined here. */
(function () {
  "use strict";
  const FJ = window.FJ, FJNet = window.FJNet;
  if (!FJ || typeof FJ.startMultiplayer !== "function" || !FJNet || typeof FJNet.create !== "function") return;
  const stage = document.getElementById("stage");
  const mainEl = document.getElementById("main");
  const menuCard = document.querySelector("#ovMenu .card");
  if (!stage || !mainEl || !menuCard) return;

  /* ------------------------------ constants ------------------------------ */
  const MAX_PLAYERS = 10;
  const NAME_KEY = "frogjump.mpname";   // mirror of the profile name (window.FJProfile, index.html)
  const BUZZ = { off: null, soft: { ms: 600, cd: 8000 }, normal: { ms: 1000, cd: 5000 } };
  const PROGRESS_GAP = 500;      // progress at most 2x per second
  const COUNTDOWN_MS = 3000;      // 3-2-1 before every round
  const TICK_MS = 125;           // snapshots ~8x per second, ghost position at most 8x per second
  const GHOST_SPEED = 4.5;       // cells per second for keys / d-pad
  const MAX_GHOSTS = 5;
  // frog colours (palette from the game core); every player in a room has a different one
  const COLORS = typeof FJ.frogColors === "function" ? FJ.frogColors() : [{ name: "Grün", body: "#5fcf3a", dark: "#2f7d1f" }];
  const colorOf = c => COLORS[c] || COLORS[0];          // at most 5 bee ghosts at a time; further dead players only watch
  // buzz cooldown shrinks by 5 % for every further active ghost (more ghosts = harder, but bounded:
  // Normal 5 s -> 4 s with 5 ghosts, ~10 -> 14 buzzes per minute; see tools/test/ghost_buzz.py)
  const BUZZ_PER_GHOST = -0.05;
  const BUZZ_RANGE = 1.5;        // a ghost can only buzz within 1.5 cells of the leader's frog
  const BUZZ_SLACK = 0.75;       // extra distance the leader accepts (positions arrive ~0.1-0.2 s late)
  const FROG_STALE = 3000;       // other frogs on a shared pond disappear after 3 s without news
  const MSG_EVENTS = ["settings", "start", "progress", "snap", "ghost", "act", "buzzed", "end", "lobby", "frog", "pop", "ate", "ach"];

  /* ------------------------------- helpers ------------------------------- */
  const now = () => performance.now();
  const fmt = n => Number(n || 0).toLocaleString("de-DE");
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const num = (v, d) => (typeof v === "number" && isFinite(v) ? v : d);
  function el(tag, props, kids) {
    const e = document.createElement(tag);
    if (props) for (const k in props) {
      if (k === "class") e.className = props[k];
      else if (k === "text") e.textContent = props[k];
      else if (k === "style") e.style.cssText = props[k];
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), props[k]);
      else e.setAttribute(k, props[k]);
    }
    (kids || []).forEach(c => { if (c != null) e.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
    return e;
  }
  function lsGet(k) { try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function show(id) {
    if (typeof window.showOverlay === "function") window.showOverlay(id);
    else document.querySelectorAll(".overlay").forEach(o => o.classList.toggle("show", o.id === id));
    // the d-pad is useless on the lobby screens: hide it there to give the cards room
    const lobby = /^ovMp/.test(id) && id !== "ovMpLeave";
    if (document.body.classList.contains("mp-lobby") !== lobby) { document.body.classList.toggle("mp-lobby", lobby); relayout(); }
  }
  function hideAll() {
    document.body.classList.remove("mp-lobby");
    if (typeof window.hideOverlays === "function") window.hideOverlays();
    else document.querySelectorAll(".overlay").forEach(o => o.classList.remove("show"));
  }
  const relayout = () => { try { window.dispatchEvent(new Event("resize")); } catch (e) {} };
  const safe = fn => function () { try { return fn.apply(this, arguments); } catch (e) { console.error("[mp]", e); } };
  // keep the game's global key handler (WASD/arrows) away from our text fields
  function textInput(props) {
    const i = el("input", Object.assign({ class: "mp-in", autocomplete: "off", spellcheck: "false" }, props));
    i.addEventListener("keydown", e => e.stopPropagation());
    i.addEventListener("keyup", e => e.stopPropagation());
    return i;
  }

  /* --------------------------------- CSS --------------------------------- */
  const css = `
  .mp-in { width:100%; padding:12px 14px; border-radius:12px; border:1px solid rgba(255,255,255,.2);
    background:rgba(255,255,255,.08); color:var(--ink); font:inherit; font-size:18px; text-align:center;
    user-select:text; -webkit-user-select:text; touch-action:auto; }
  .mp-in:focus { outline:none; border-color:var(--green); }
  .card .mp-hint { font-size:13px; margin:8px 0 4px; line-height:1.4; }
  .card .mp-hint a { color:var(--muted); }
  .mp-err { color:#ffb4a6; font-size:14px; min-height:0; margin:6px 0 0; }
  .mp-err:empty { display:none; }
  .mp-label { text-align:left; font-size:11px; color:var(--muted); text-transform:uppercase; letter-spacing:.08em;
    font-weight:700; margin:10px 2px 4px; }
  body.mp-lobby #pad { display:none !important; }
  table.hs td.mp-n { text-align:left; overflow-wrap:anywhere; }
  .mp-seg { display:grid; grid-auto-flow:column; grid-auto-columns:1fr; gap:6px; padding:5px;
    background:rgba(255,255,255,.07); border-radius:16px; }
  .mp-seg button { border:0; border-radius:12px; padding:8px 4px; font:inherit; font-weight:700; font-size:15px;
    color:var(--muted); background:transparent; cursor:pointer; line-height:1.2; }
  .mp-seg button small { display:block; font-weight:600; font-size:11.5px; opacity:.85; }
  .mp-seg button.on { background:rgba(108,194,74,.25); color:var(--ink); box-shadow:inset 0 0 0 2px var(--green); }
  .mp-seg.ro button { pointer-events:none; cursor:default; }
  .mp-seg.ro button.on { background:rgba(255,255,255,.12); box-shadow:inset 0 0 0 2px rgba(255,255,255,.35); }
  .mp-rooms { margin:4px 0 2px; text-align:left; max-height:42vh; overflow:auto; }
  .mp-room { display:flex; align-items:center; gap:10px; padding:9px 10px; margin:6px 0; border-radius:14px;
    background:rgba(255,255,255,.07); }
  .mp-room .mp-ri { flex:1; min-width:0; }
  .mp-room b { display:block; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; font-size:16px; }
  .mp-room small { color:var(--muted); font-size:13px; }
  .mp-room small .run { color:var(--gold); }
  .mp-small { border:0; border-radius:12px; padding:9px 12px; font:inherit; font-weight:700; font-size:15px;
    color:#10240a; background:var(--green); box-shadow:inset 0 -3px 0 var(--green-d); cursor:pointer; }
  .mp-small:disabled { background:rgba(255,255,255,.1); color:var(--muted); box-shadow:none; cursor:default; }
  .mp-empty { color:var(--muted); text-align:center; padding:16px 6px; font-size:15px; line-height:1.4; }
  .mp-coderow { display:flex; gap:8px; margin-top:9px; }
  .mp-coderow .mp-in { flex:1; min-width:0; text-transform:uppercase; letter-spacing:.25em; font-weight:800; padding:10px; }
  .mp-coderow .mp-small { flex:0 0 auto; }
  .mp-codebox { margin:2px 0 6px; }
  .mp-codebox small { display:block; color:var(--muted); font-size:12px; letter-spacing:.08em; text-transform:uppercase; font-weight:700; }
  .mp-code { font-size:40px; font-weight:800; letter-spacing:.2em; color:var(--gold); line-height:1.1;
    padding-left:.2em; user-select:text; -webkit-user-select:text; }
  .mp-players { list-style:none; padding:0; margin:2px 0; text-align:left; display:grid;
    grid-template-columns:repeat(auto-fill, minmax(200px, 1fr)); gap:5px; }
  .mp-hello { display:flex; align-items:baseline; justify-content:center; gap:10px; margin:-6px 0 6px; }
  .mp-hello .sub { margin:0 !important; }
  .mp-rename { border:0; background:none; padding:0; font:inherit; font-size:14px; color:var(--muted); text-decoration:underline; cursor:pointer; }
  .mp-guestsum { display:none; padding:9px 12px; border-radius:12px; background:rgba(255,255,255,.07); font-size:15px;
    font-weight:700; text-align:left; line-height:1.4; }
  #ovMpRoom.guest .mp-guestsum { display:block; }
  #ovMpRoom:not(.guest) .mp-col > .mp-label:first-child { display:none; }
  #ovMpRoom.guest .mp-hostset { display:none; }
  .mp-foot { display:flex; flex-wrap:wrap; gap:0 8px; }
  .mp-foot .mp-wait { flex:1 1 100%; margin:4px 0 0; }
  .mp-foot .btn { flex:1 1 0; width:auto; margin-top:8px; }
  .mp-foot .btn:not(.alt) { order:2; flex-grow:1.6; }
  .mp-players li { padding:7px 10px; border-radius:12px; background:rgba(255,255,255,.07); font-size:15px;
    white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .mp-players li.me { box-shadow:inset 0 0 0 2px rgba(255,207,63,.6); }
  .mp-dot { display:inline-block; width:.8em; height:.8em; border-radius:50%; margin-right:5px; vertical-align:-.05em;
    box-shadow:inset 0 0 0 2px rgba(0,0,0,.25); flex:0 0 auto; }
  .mp-colors { display:grid; grid-template-columns:repeat(5, 1fr); gap:6px; margin:2px 0 4px; }
  .mp-colors button { height:34px; border-radius:12px; border:0; cursor:pointer; box-shadow:inset 0 -4px 0 rgba(0,0,0,.25); }
  .mp-colors button.on { outline:3px solid var(--gold); outline-offset:2px; }
  .mp-colors button:disabled { opacity:.25; cursor:default; }
  .mp-rated { display:flex; gap:10px; align-items:flex-start; margin:10px 0 2px; font-size:14px; text-align:left; cursor:pointer; }
  .mp-rated input { width:20px; height:20px; accent-color:var(--green); flex:0 0 auto; margin-top:1px; }
  .mp-rated small { display:block; color:var(--muted); font-size:12.5px; }
  #ovMpEnd td.elo { white-space:nowrap; font-size:13px; color:var(--muted); text-align:right; }
  #ovMpEnd td.elo b.up { color:#8fe07a; } #ovMpEnd td.elo b.down { color:#ff9b9b; }
  .mp-ri { margin-right:3px; }
  .mp-bt { margin-left:5px; font-size:11.5px; color:var(--muted); font-weight:400; white-space:nowrap; }
  #mpBar .chip .mp-bt { display:none; }
  .mp-ach .h { font-weight:800; color:var(--gold); margin-bottom:2px; }
  .mp-badges, .mp-ach { margin:8px 0 0; padding:8px 10px; border-radius:12px; background:rgba(255,207,63,.12); font-size:14px; line-height:1.5; }
  .card .mp-wait { font-size:14px; margin:10px 0 0; }
  .mp-invite { display:inline-flex; align-items:center; gap:6px; margin:2px 0 4px; padding:8px 14px; border:0; border-radius:12px;
    font:inherit; font-weight:700; font-size:15px; color:var(--ink); background:rgba(255,255,255,0.12); cursor:pointer; }
  .mp-invite-msg { display:block; min-height:18px; font-size:13px; color:var(--gold); }
  #mpCountdown { position:absolute; inset:0; z-index:6; display:none; place-items:center; pointer-events:none;
    background:rgba(5,18,32,0.72); backdrop-filter:blur(4px); -webkit-backdrop-filter:blur(4px);
    font-size:min(34vw,160px); font-weight:900; color:var(--gold); text-shadow:0 6px 0 rgba(0,0,0,.35); }
  #mpCountdown.show { display:grid; }
  /* "you are a bee ghost now": short explanation over the pond */
  #mpGhostIntro { position:absolute; inset:0; z-index:6; display:none; place-items:center; padding:16px;
    background:rgba(5,18,32,0.55); backdrop-filter:blur(2px); -webkit-backdrop-filter:blur(2px); }
  #mpGhostIntro.show { display:grid; animation:mpIn .25s ease-out; }
  @keyframes mpIn { from { opacity:0; transform:scale(.96); } to { opacity:1; transform:none; } }
  #mpGhostIntro .box { max-height:100%; overflow:auto; max-width:340px; background:#12324a; border:2px solid rgba(215,184,255,.55);
    border-radius:20px; padding:18px 18px 14px; text-align:left; box-shadow:0 12px 40px rgba(0,0,0,.45); }
  #mpGhostIntro h3 { margin:0 0 6px; font-size:19px; text-align:center; }
  #mpGhostIntro p { margin:6px 0; font-size:15px; line-height:1.4; color:var(--ink); }
  #mpGhostIntro p.s { color:var(--muted); font-size:14px; }
  #mpGhostIntro ul { margin:8px 0; padding:0; list-style:none; }
  #mpGhostIntro li { display:flex; gap:10px; align-items:flex-start; padding:4px 0; font-size:14px; line-height:1.35; }
  #mpGhostIntro li .i { font-size:22px; line-height:1; width:28px; text-align:center; flex:0 0 auto; }
  #mpGhostIntro button { width:100%; margin-top:8px; padding:11px; border:0; border-radius:14px; font:inherit; font-weight:800;
    font-size:16px; background:var(--green, #6cc24a); color:#10220b; cursor:pointer; }
  @media (max-height:520px) {
    #mpGhostIntro { padding:6px; }
    #mpGhostIntro .box { max-width:460px; padding:10px 14px 10px; }
    #mpGhostIntro h3 { font-size:17px; margin-bottom:2px; }
    #mpGhostIntro li { padding:2px 0; font-size:13.5px; }
    #mpGhostIntro li .i { font-size:18px; }
    #mpGhostIntro button { margin-top:4px; padding:8px; }
  }
  #mpCountdown span { animation: mpPop .9s ease-out both; }
  @keyframes mpPop { 0% { transform:scale(1.6); opacity:0 } 25% { transform:scale(1); opacity:1 } 100% { transform:scale(.85); opacity:.9 } }
  .card h2.mp-title { margin-bottom:4px; overflow-wrap:anywhere; }
  table.hs tr.mp-top td:first-child { font-size:20px; }
  /* in-game bar: top strip in portrait, side column in landscape */
  #mpBar { display:none; flex:0 0 auto; min-width:0; min-height:0; gap:5px; }
  body.mp-game #mpBar { display:flex; }
  #mpBar .mp-top { display:flex; gap:5px; align-items:stretch; min-width:0; }
  #mpBar .mp-rank { display:flex; flex-wrap:wrap; gap:4px; overflow:auto; min-width:0; flex:1; max-height:80px; scrollbar-width:none; }
  #mpBar .mp-rank::-webkit-scrollbar { display:none; }
  #mpBar .chip { flex:0 0 auto; display:flex; align-items:center; gap:4px; padding:4px 8px; border-radius:10px;
    background:rgba(255,255,255,.08); font-size:12.5px; line-height:1.15; white-space:nowrap; }
  #mpBar .chip .n { font-weight:700; max-width:7.5em; overflow:hidden; text-overflow:ellipsis; }
  #mpBar .chip .v { color:var(--muted); font-variant-numeric:tabular-nums; }
  #mpBar .chip.me { box-shadow:inset 0 0 0 1.5px var(--gold); }
  #mpBar .chip.lead { background:rgba(255,207,63,.18); }
  #mpBar .chip.out { opacity:.6; }
  #mpBar .mp-look { flex:0 0 auto; display:none; border:0; border-radius:10px; background:rgba(255,255,255,.1);
    color:var(--ink); font:inherit; font-size:13px; font-weight:700; padding:0 9px; cursor:pointer; white-space:nowrap; }
  body.mp-shared:not(.mp-ghost) #mpBar .mp-look { display:block; }
  .mp-lookbox { margin-top:4px; }
  body.touch #mpBar .mp-look .lbl { display:none; }
  .mp-look-toast { position:absolute; left:50%; top:10px; transform:translateX(-50%); z-index:7; pointer-events:none;
    padding:6px 12px; border-radius:12px; background:rgba(20,40,30,.85); color:#fff; font-size:13px; font-weight:700; white-space:nowrap; }
  #mpBar .mp-exit { flex:0 0 auto; width:34px; border:0; border-radius:10px; background:rgba(255,255,255,.1);
    color:var(--ink); font-size:15px; cursor:pointer; }
  #mpBar .mp-ghost { display:none; gap:6px; align-items:center; min-width:0; }
  body.mp-ghost #mpBar .mp-ghost { display:flex; }
  #mpBar .mp-gl { flex:1; min-width:0; font-size:12.5px; color:var(--muted); line-height:1.25; }
  #mpBar .mp-gl b { color:var(--ink); }
  #mpBar .mp-gb { display:flex; gap:6px; flex:0 0 auto; }
  #mpBar .mp-gb button { border:0; border-radius:12px; padding:8px 10px; font:inherit; font-weight:700; font-size:14px;
    color:var(--ink); background:rgba(127,140,255,.3); box-shadow:inset 0 -3px 0 rgba(0,0,0,.25); cursor:pointer;
    white-space:nowrap; touch-action:manipulation; }
  #mpBar .mp-gb button:active { transform:translateY(2px); box-shadow:none; }
  #mpBar .mp-gb button:disabled { opacity:.5; cursor:default; transform:none; }
  #mpBar .mp-gb button.flash { background:rgba(108,194,74,.55); }
  #mpBar .mp-gb button.ready, .dpad .mp-gbtn.ready { box-shadow:0 0 0 2px #ffd54a, 0 0 12px rgba(255,213,74,.55); }
  /* touch: the ghost buttons sit in the empty bottom corners of the d-pad (thumb reach):
     Erschrecken bottom left, Fressen bottom right */
  .dpad .mp-gbtn { display:none; flex-direction:column; align-items:center; justify-content:center; gap:1px; padding:2px;
    font-size:11px; font-weight:700; line-height:1.1; background:rgba(127,140,255,.35); color:var(--ink); }
  .dpad .mp-gbtn .i { font-size:22px; line-height:1; }
  .dpad .mp-gbtn:disabled { opacity:.45; }
  .dpad .mp-gbtn.flash { background:rgba(108,194,74,.55); }
  .dpad .mp-gb-buzz { grid-column:1; grid-row:3; }
  .dpad .mp-gb-eat { grid-column:3; grid-row:3; }
  body.touch.mp-ghost .dpad .mp-gbtn { display:flex; }
  #mpBar .mp-gb { display:none; }
  .dpad .mp-gb-eat, .mp-gkeys .mp-gk-eat { display:none !important; }   /* eating happens by flying over */   /* actions live below the pond (PC) or in the d-pad (touch) */
  /* PC: big action bar below the pond, with the keys on it */
  .mp-gkeys { display:none; gap:12px; justify-content:center; width:100%; max-width:560px; }
  body.mp-ghost:not(.touch) #pad { display:grid; }
  body.mp-ghost:not(.touch) #pad .dpad { display:none; }
  body.mp-ghost:not(.touch) .mp-gkeys { display:flex; }
  .mp-gkeys button { flex:1; display:flex; align-items:center; justify-content:center; gap:10px; min-height:58px; padding:8px 14px;
    border:0; border-radius:16px; font:inherit; font-size:18px; font-weight:800; color:var(--ink); cursor:pointer;
    background:rgba(127,140,255,.38); box-shadow:inset 0 -4px 0 rgba(0,0,0,.25); }
  .mp-gkeys button .i { font-size:26px; line-height:1; }
  .mp-gkeys button kbd { font:inherit; font-size:13px; font-weight:700; padding:3px 8px; border-radius:7px;
    background:rgba(255,255,255,.16); box-shadow:inset 0 -2px 0 rgba(0,0,0,.3); color:var(--muted); white-space:nowrap; }
  .mp-gkeys button:disabled { opacity:.45; cursor:default; }
  .mp-gkeys button.ready { box-shadow:0 0 0 3px #ffd54a, 0 0 16px rgba(255,213,74,.6); }
  .mp-gkeys button.flash { background:rgba(108,194,74,.6); }
  /* wide screens: the pad column sits right of the pond -> buttons stacked */
  @media (orientation: landscape) {
    body.mp-ghost:not(.touch) #pad { padding: 8px 18px 8px 6px; }
    .mp-gkeys { flex-direction:column; width:290px; }
    .mp-gkeys button { justify-content:flex-start; min-height:64px; }
    .mp-gkeys button kbd { margin-left:auto; }
  }
  body.mp-game #bPause { visibility:hidden; }
  .mp-ghint { display:none; }
  #mpBar .mp-exit .lbl { display:none; }
  /* big screens with mouse/keyboard: wider, readable side column; ghost hint next to the action buttons */
  @media (min-width:1000px) and (min-height:600px) and (orientation: landscape) {
    body:not(.touch) #mpBar { width:240px; padding:12px 4px 12px 14px; }
    body:not(.touch) #mpBar .mp-rank { gap:6px; }
    body:not(.touch) #mpBar .chip { font-size:15px; padding:8px 12px; border-radius:12px; gap:6px; }
    body:not(.touch) #mpBar .mp-dot { width:.9em; height:.9em; }
    body:not(.touch) #mpBar .chip { flex-wrap:wrap; }
    body:not(.touch) #mpBar .chip .mp-bt { display:block; order:9; flex-basis:100%; margin:-2px 0 0 1.6em; }
    body:not(.touch) #mpBar .mp-exit { height:38px; font-size:15px; font-weight:700; padding:0 14px; }
    body:not(.touch) #mpBar .mp-exit .lbl { display:inline; }
    body:not(.touch).mp-ghost #mpBar .mp-ghost { display:none; }
    body:not(.touch) .mp-gkeys { width:300px; gap:14px; }
    body:not(.touch) .mp-ghint { display:block; font-size:15px; line-height:1.45; color:var(--muted); padding:0 2px 4px; }
    body:not(.touch) .mp-ghint b { color:var(--ink); }
    body:not(.touch) #ovMpRoom .card { width:min(94vw, 820px); }
    body:not(.touch) .mp-roomcols { display:grid; grid-template-columns:1fr 1fr; gap:26px; text-align:left; }
    body:not(.touch) .mp-roomcols .mp-col:first-child { text-align:center; }
    body:not(.touch) .mp-ghint .h { font-size:18px; font-weight:800; color:var(--ink); margin-bottom:4px; }
  }
  .mp-wait-note { position:absolute; left:50%; bottom:10px; transform:translateX(-50%); z-index:6; pointer-events:none;
    max-width:92%; padding:7px 14px; border-radius:14px; background:rgba(20,40,30,.82); color:#fff; font-size:14px;
    font-weight:700; text-align:center; box-shadow:0 4px 14px rgba(0,0,0,.25); }
  .mp-offline-note { position:absolute; left:50%; top:8px; transform:translateX(-50%); z-index:6; pointer-events:none;
    padding:6px 12px; border-radius:12px; background:rgba(233,83,60,.9); color:#fff; font-size:13px; font-weight:700;
    white-space:nowrap; }
  @media (orientation: portrait) {
    #mpBar { flex-direction:column; padding:5px 8px 0; }
  }
  @media (orientation: landscape) {
    #mpBar { flex-direction:column; width:156px; padding:6px 0 6px 8px; }
    #mpBar .mp-top { flex-direction:column-reverse; flex:1 1 auto; min-height:0; }
    #mpBar .mp-rank { flex-direction:column; flex-wrap:nowrap; flex:1 1 auto; max-height:none; }
    #mpBar .chip { flex-wrap:wrap; }
    #mpBar .chip .n { max-width:none; flex:1; }
    #mpBar .mp-exit { width:auto; height:30px; align-self:flex-start; padding:0 10px; }
    #mpBar .mp-ghost { flex-direction:column; align-items:stretch; }
    #mpBar .mp-gb { flex-direction:column; }
  }`;
  document.head.appendChild(el("style", { id: "mpStyle" }, [css]));

  /* ---------------------------------- DOM -------------------------------- */
  function overlay(id, kids) {
    const o = el("div", { class: "overlay", id }, [el("div", { class: "card" }, kids)]);
    stage.appendChild(o);
    return o;
  }
  function seg(options, onPick) {
    const s = el("div", { class: "mp-seg", role: "radiogroup" });
    options.forEach(([v, label, sub]) => {
      const b = el("button", { type: "button", role: "radio", "data-v": v }, [label, sub ? el("small", { text: sub }) : null]);
      b.addEventListener("click", () => { if (!s.classList.contains("ro")) onPick(v); });
      s.appendChild(b);
    });
    s.set = (v, ro) => {
      s.classList.toggle("ro", !!ro);
      s.querySelectorAll("button").forEach(b => {
        const on = b.dataset.v === String(v); b.classList.toggle("on", on); b.setAttribute("aria-checked", on);
      });
    };
    return s;
  }

  // menu entry
  const tiles = document.getElementById("menuTiles");
  const bMp = tiles
    ? el("button", { class: "tile mp", id: "bMp", type: "button" }, [el("span", { class: "ti-ic", text: "👥" }), el("b", { text: "Mehrspieler" }), el("small", { text: "Mit Freunden, jeder am eigenen Handy" })])
    : el("button", { class: "btn alt", id: "bMp", type: "button", text: "👥 Mehrspieler" });
  if (tiles) tiles.appendChild(bMp);
  else menuCard.appendChild(bMp);

  // not configured
  overlay("ovMpNA", [
    el("h2", { text: "Mehrspieler" }),
    el("p", { text: "Mehrspieler ist noch nicht eingerichtet." }),
    el("p", { class: "mp-hint", text: "Dafür fehlt noch die Verbindung zum Server. Bis dahin: einfach allein weiterhüpfen!" }),
    el("button", { class: "btn alt", type: "button", text: "Zurück", onclick: () => show("ovMenu") }),
  ]);

  // 1. name
  const inviteHint = el("p", { class: "mp-invite-msg" });
  const inName = textInput({ id: "mpName", maxlength: "12", placeholder: "Spitzname", enterkeyhint: "go" });
  const bNameOk = el("button", { class: "btn", type: "button", text: "Weiter" });
  const nameErr = el("p", { class: "err", id: "mpNameErr" });
  overlay("ovMpName", [
    el("h2", { text: "Mehrspieler" }),
    inviteHint,
    el("p", { style: "margin-bottom:8px", text: "Wie sollen dich die anderen sehen?" }),
    inName,
    nameErr,
    el("p", { class: "mp-hint", text: "Bitte einen Spitznamen, keinen vollen echten Namen verwenden." }),
    bNameOk,
    el("button", { class: "btn alt", type: "button", text: "Zurück", onclick: () => show("ovMenu") }),
    el("p", { class: "mp-hint", style: "margin-top:12px" }, [
      "Für Mehrspieler werden Spitzname und Spielstände über Supabase (EU) übertragen. ",
      el("a", { href: "datenschutz.html", target: "_blank", rel: "noopener", text: "Datenschutz" }),
    ]),
  ]);

  // 2. room list
  const roomsBox = el("div", { class: "mp-rooms" });
  const listErr = el("p", { class: "mp-err" });
  const inCode = textInput({ maxlength: "4", placeholder: "CODE", autocapitalize: "characters", enterkeyhint: "go" });
  const bCode = el("button", { class: "mp-small", type: "button", text: "Mit Code beitreten", disabled: "" });
  const listHello = el("p", { class: "sub", style: "margin:-6px 0 6px" });
  const bRename = el("button", { class: "mp-rename", type: "button", text: "Name ändern" });
  overlay("ovMpList", [
    el("h2", { text: "Räume" }),
    el("div", { class: "mp-hello" }, [listHello, bRename]),
    roomsBox,
    el("button", { class: "btn", type: "button", text: "Raum erstellen", onclick: () => openCreate() }),
    el("div", { class: "mp-coderow" }, [inCode, bCode]),
    listErr,
    el("button", { class: "btn alt", type: "button", text: "Zurück", onclick: () => { stopWatch(); show("ovMenu"); } }),
    el("p", { class: "mp-hint", style: "margin-top:12px" }, [
      "Für Mehrspieler werden Spitzname und Spielstände über Supabase (EU) übertragen. ",
      el("a", { href: "datenschutz.html", target: "_blank", rel: "noopener", text: "Datenschutz" }),
    ]),
  ]);

  // 3. create room
  const inRoom = textInput({ maxlength: "24", placeholder: "Raumname", enterkeyhint: "go" });
  let createPublic = true;
  const segVis = seg([["1", "Öffentlich", "in der Liste"], ["0", "Privat", "nur mit Code"]], v => {
    createPublic = v === "1"; segVis.set(v);
  });
  const createErr = el("p", { class: "mp-err" });
  const bCreate = el("button", { class: "btn", type: "button", text: "Erstellen" });
  overlay("ovMpCreate", [
    el("h2", { text: "Raum erstellen" }),
    el("div", { class: "mp-label", text: "Name des Raums" }),
    inRoom,
    el("div", { class: "mp-label", text: "Sichtbarkeit" }),
    segVis,
    createErr,
    bCreate,
    el("button", { class: "btn alt", type: "button", text: "Zurück", onclick: () => openList() }),
  ]);

  // 4. waiting room
  const roomTitle = el("h2", { class: "mp-title" });
  const roomCode = el("div", { class: "mp-code" });
  const playersUl = el("ul", { class: "mp-players" });
  const colorBox = el("div", { class: "mp-colors" });
  // multiplayer rating (Elo): opt-in per device, only with a Supabase project
  const ratedChk = el("input", { type: "checkbox" });
  // pre-ticked on devices that never chose ("0" = explicit no, remembered); stored as "1" with the
  // first rated round, so profile.hasOnline() knows there are Elo rows that carry the name
  ratedChk.checked = lsGet("frogjump.mpRated") !== "0";
  ratedChk.addEventListener("change", () => lsSet("frogjump.mpRated", ratedChk.checked ? "1" : "0"));
  const ratedBox = el("label", { class: "mp-rated" }, [ratedChk,
    el("span", {}, ["🏅 In die Mehrspieler-Wertung (Elo) eintragen",
      el("small", { text: "Spitzname und Wertung sind dann öffentlich. Monatliche Saison mit Abzeichen." })])]);
  const ratingOn = () => !!(window.FJBoard && FJBoard.available && FJBoard.available() && FJBoard.mpSubmit) && ratedChk.checked;
  const playersLbl = el("div", { class: "mp-label" });
  const segLives = seg([["1", "1 Leben"], ["3", "3 Leben"]], v => hostSet("lives", +v));
  const segMode = seg([["grow", "Wachsend"], ["fixed", "Klassisch"]], v => hostSet("mode", v));
  const segBuzz = seg([["off", "Aus"], ["soft", "Sanft"], ["normal", "Normal"]], v => hostSet("buzz", v));
  const buzzHint = el("div", { class: "mp-hint" });
  const segPonds = seg([["own", "Jeder eigener"], ["shared", "Gemeinsam"], ["sync", "Zusammen"]], v => hostSet("ponds", v));
  const pondsHint = el("div", { class: "mp-hint" });
  // how visible the other frogs are on a shared pond (own choice, not a host setting)
  const LOOKS = [["full", "Normal"], ["light", "Durchsichtig"], ["faint", "Kaum sichtbar"]];
  const getLook = () => (FJ.peerLook ? FJ.peerLook() : "light");
  const segLook = seg(LOOKS, v => { setLook(v); });
  const lookBox = el("div", { class: "mp-lookbox" }, [el("div", { class: "mp-label", text: "Andere Frösche (nur für dich)" }), segLook]);
  function setLook(v) {
    try { if (FJ.peerLook) FJ.peerLook(v); } catch (e) {}
    segLook.set(getLook(), false);
    renderLookBtn();
  }
  const roomWait = el("p", { class: "mp-wait" });
  const guestSum = el("div", { class: "mp-guestsum" });
  const bStart = el("button", { class: "btn", type: "button", text: "Start" });
  const bInvite = el("button", { class: "mp-invite", type: "button", text: "📤 Freunde einladen" });
  const inviteMsg = el("span", { class: "mp-invite-msg" });
  const countdownEl = el("div", { id: "mpCountdown", "aria-live": "assertive" });
  stage.appendChild(countdownEl);
  const introEl = el("div", { id: "mpGhostIntro", role: "dialog", "aria-live": "polite" });
  stage.appendChild(introEl);
  let introTimer = 0;
  function hideIntro() { introEl.classList.remove("show"); clearTimeout(introTimer); introTimer = 0; }
  introEl.addEventListener("click", hideIntro);
  // explains in a few lines where you are and what you can do now (closes itself after 9 s or on a tap)
  function showGhostIntro() {
    if (!G) return;
    const lead = G.leaderId ? G.roster.get(G.leaderId) : null, leadName = lead ? lead.name : "dem Führenden";
    const touch = document.body.classList.contains("touch"), b = BUZZ[G.settings.buzz];
    const items = [];
    const li = (i, kids) => el("li", {}, [el("span", { class: "i", text: i }), el("span", {}, kids)]);
    let body;
    if (!amActiveGhost()) {
      body = [el("h3", { text: "👀 Du schaust zu" }),
        el("p", {}, ["Du siehst jetzt den Teich von ", el("b", { text: leadName }), " (🏆 führt)."]),
        el("p", { class: "s", text: "Alle " + MAX_GHOSTS + " Geisterplätze sind belegt – die Runde endet, wenn alle raus sind." })];
    } else {
      items.push(li("👀", ["Du siehst jetzt den Teich von ", el("b", { text: leadName }), " (🏆 führt)."]));
      items.push(li("🟡", ["Dein Geist leuchtet gelb. Steuern: " + (touch ? "Steuerkreuz" : "Pfeiltasten") + "."]));
      if (b) items.push(li("🐝", [el("b", { text: "Erschrecken" }), ": ganz nah ran (gestrichelter Kreis) → " + secs(b.ms) + " kein Sprung. Knopf " + (touch ? "unten links" : "oder Leertaste") + "."]));
      items.push(li("🔵", [el("b", { text: "Fressen" }), ": einfach über einen blauen Punkt fliegen – weg ist er."]));
      body = [el("h3", { text: "👻 Du bist jetzt eine Geister-Biene!" }), el("ul", {}, items)];
    }
    introEl.replaceChildren(el("div", { class: "box" }, [...body, el("button", { type: "button", text: "Los geht's!" })]));
    introEl.classList.add("show");
    clearTimeout(introTimer);
    introTimer = setTimeout(hideIntro, 9000);
  }
  // two columns on big screens (players | settings), one column otherwise
  overlay("ovMpRoom", [
    el("div", { class: "mp-roomcols" }, [
      el("div", { class: "mp-col" }, [
        roomTitle,
        el("div", { class: "mp-codebox" }, [el("small", { text: "Code zum Beitreten" }), roomCode]),
        bInvite, inviteMsg,
        playersLbl,
        playersUl,
        el("div", { class: "mp-label", text: "Deine Froschfarbe" }), colorBox,
        ratedBox,
      ]),
      el("div", { class: "mp-col" }, [
        el("div", { class: "mp-label", text: "Einstellungen" }), guestSum,
        el("div", { class: "mp-hostset" }, [
          el("div", { class: "mp-label", text: "Leben" }), segLives,
          el("div", { class: "mp-label", text: "Modus" }), segMode,
          el("div", { class: "mp-label", text: "Teiche" }), segPonds]),
        pondsHint, lookBox,
        el("div", { class: "mp-hostset" }, [
          el("div", { class: "mp-label", text: "Geister dürfen erschrecken" }), segBuzz]), buzzHint,
      ]),
    ]),
    el("div", { class: "card-foot mp-foot" }, [
      roomWait,
      bStart,
      el("button", { class: "btn alt", type: "button", text: "Verlassen", onclick: () => leaveRoom() }),
    ]),
  ]);

  // 8. end of round
  const endTable = el("table", { class: "hs" });
  const endWait = el("p", { class: "mp-wait" });
  const bAgain = el("button", { class: "btn", type: "button", text: "Neue Runde" });
  const endBadges = el("div", { class: "mp-badges" });
  const endAch = el("div", { class: "mp-ach", id: "mpEndAch", style: "display:none" });
  overlay("ovMpEnd", [
    el("h2", { text: "Rangliste" }),
    endTable,
    endAch,
    endBadges,
    endWait,
    bAgain,
    el("button", { class: "btn alt", type: "button", text: "Verlassen", onclick: () => leaveRoom() }),
  ]);

  // leave during a round
  overlay("ovMpLeave", [
    el("h2", { text: "Runde verlassen?" }),
    el("p", { text: "Du verlässt den Raum und kannst in dieser Runde nicht mehr mitspielen." }),
    el("button", { class: "btn", type: "button", text: "Weiterspielen", onclick: () => hideAll() }),
    el("button", { class: "btn alt", type: "button", text: "Verlassen", onclick: () => leaveRoom() }),
  ]);

  // in-game bar (first child of #main: above the pond in portrait, left of it in landscape)
  const rankBox = el("div", { class: "mp-rank" });
  const ghostLbl = el("div", { class: "mp-gl" });
  const bEat = el("button", { type: "button", text: "🔵 Fressen" });
  const bBuzz = el("button", { type: "button", text: "🐝 Erschrecken" });
  const padBtn = (cls, icon) => {
    const b = el("button", { type: "button", class: "mp-gbtn " + cls }, [el("span", { class: "i", text: icon }), el("span", { class: "t" })]);
    const pad = document.querySelector(".dpad");
    if (pad) pad.appendChild(b);
    return b;
  };
  const pEat = padBtn("mp-gb-eat", "🔵"), pBuzz = padBtn("mp-gb-buzz", "🐝");
  pEat.querySelector(".t").textContent = "Fressen";
  // PC: the same two actions as big buttons below the pond, showing their keys
  const keyBtn = (cls, icon, key) => el("button", { type: "button", class: cls },
    [el("span", { class: "i", text: icon }), el("span", { class: "t" }), el("kbd", { text: key })]);
  const kBuzz = keyBtn("mp-gk-buzz", "🐝", "Leertaste"), kEat = keyBtn("mp-gk-eat", "🔵", "E");
  kEat.querySelector(".t").textContent = "Fressen";
  const gHint = el("div", { class: "mp-ghint" });   // big screens: the ghost hint sits with the buttons
  { const pad = document.getElementById("pad"); if (pad) pad.appendChild(el("div", { class: "mp-gkeys" }, [gHint, kBuzz, kEat])); }
  const secs = ms => (ms / 1000).toLocaleString("de-DE", { maximumFractionDigits: 1 }) + " s";
  // 👁 in the round bar (shared ponds): cycles how visible the other frogs are
  const lookBtn = el("button", { class: "mp-look", type: "button", title: "Andere Frösche durchsichtiger", "aria-label": "Andere Frösche durchsichtiger" },
    ["👁", el("span", { class: "lbl" })]);
  function renderLookBtn() {
    const v = getLook(), name = (LOOKS.find(l => l[0] === v) || LOOKS[1])[1];
    lookBtn.querySelector(".lbl").textContent = " " + name;
    lookBtn.setAttribute("aria-label", "Andere Frösche: " + name + " (tippen zum Wechseln)");
    lookBtn.title = "Andere Frösche: " + name;
  }
  const lookToast = el("div", { class: "mp-look-toast", style: "display:none", "aria-live": "polite" });
  let lookToastT = 0;
  lookBtn.addEventListener("click", () => {
    const i = LOOKS.findIndex(l => l[0] === getLook()), next = LOOKS[(i + 1) % LOOKS.length];
    setLook(next[0]);
    lookToast.textContent = "👁 Andere Frösche: " + next[1];
    lookToast.style.display = "";
    clearTimeout(lookToastT); lookToastT = setTimeout(() => { lookToast.style.display = "none"; }, 1500);
  });
  const bar = el("div", { id: "mpBar" }, [
    el("div", { class: "mp-top" }, [
      el("button", { class: "mp-exit", type: "button", "aria-label": "Runde verlassen", onclick: () => show("ovMpLeave") },
        ["🚪", el("span", { class: "lbl", text: " Verlassen" })]),
      rankBox,
      lookBtn,
    ]),
    el("div", { class: "mp-ghost" }, [ghostLbl, el("div", { class: "mp-gb" }, [bEat, bBuzz])]),
  ]);
  mainEl.insertBefore(bar, mainEl.firstChild);
  const offlineNote = el("div", { class: "mp-offline-note", style: "display:none", text: "⚠️ Verbindung unterbrochen – verbinde neu …" });
  stage.appendChild(offlineNote);
  stage.appendChild(lookToast);
  // together mode: "you made it, waiting for ..." while the others still play the level
  const waitNote = el("div", { class: "mp-wait-note", style: "display:none", "aria-live": "polite" });
  stage.appendChild(waitNote);
  function renderWait() {
    const me = G && net ? G.prog[net.id] : null;
    if (!G || G.ended || !sync() || G.ghost || !waiting(me)) { if (waitNote.style.display !== "none") waitNote.style.display = "none"; return; }
    const names = stillPlaying(me.level);
    const txt = names.length ? "⏳ Level " + (me.level - 1) + " geschafft! Warte auf: " + names.join(", ") : "⏳ Gleich geht's weiter …";
    if (waitNote.textContent !== txt) waitNote.textContent = txt;
    waitNote.style.display = "";
  }

  /* -------------------------------- state -------------------------------- */
  let net = null, room = null, unwatch = null, myName = "";
  let settings = { lives: 3, mode: "grow", buzz: "soft", ponds: "own" };
  let roundNo = 0;
  let G = null;            // state of the current round (null when no round is running)
  let lastRanking = null;
  // achievements stage 2: own frog rank icon + title from the profile (index.html), peers' badges come with presence
  function cleanBadge(b) {
    if (!b || typeof b !== "object") return null;
    const i = typeof b.i === "string" ? Array.from(b.i).slice(0, 4).join("") : "";
    const t = typeof b.t === "string" ? b.t.replace(/[\u0000-\u001f<>]/g, "").slice(0, 20) : "";
    const h = typeof b.h === "string" && /^[a-z]{2,12}$/.test(b.h) ? b.h : "";   // hat id (wardrobe), drawn by index.html
    const p = typeof b.p === "string" && /^[a-z]{2,12}$/.test(b.p) ? b.p : "";   // pattern id (wardrobe)
    return i || t || h || p ? { i, t, h, p } : null;
  }
  function myBadge() {
    const P = window.FJProfile;
    if (!P || typeof P.badge !== "function") return null;
    try { const b = P.badge() || {}; return cleanBadge({ i: b.icon, t: b.title, h: b.hat, p: b.pat }); } catch (e) { return null; }
  }
  function syncBadge() { if (net && typeof net.setBadge === "function") { try { net.setBadge(myBadge()); } catch (e) {} } }
  // rank icon before a name, title as small muted text after it (textContent only)
  function nameParts(name, badge, suffix) {
    const out = [];
    if (badge && badge.i) out.push(el("span", { class: "mp-ri", text: badge.i }));
    out.push(el("span", { class: "n", text: name + (suffix || "") }));
    if (badge && badge.t) out.push(el("span", { class: "mp-bt", text: badge.t }));
    return out;
  }
  // unlocked achievements of the current round: [{ who, list: [{ icon, t, tier }] }]
  let roundAch = { round: -1, items: [] };
  function cleanAchList(list) {
    return (Array.isArray(list) ? list : []).slice(0, 5).filter(a => a && typeof a === "object").map(a => ({
      icon: typeof a.icon === "string" ? Array.from(a.icon).slice(0, 4).join("") : "",
      t: typeof a.t === "string" ? a.t.replace(/[\u0000-\u001f<>]/g, "").slice(0, 30) : "",
      tier: typeof a.tier === "string" ? a.tier.slice(0, 10) : "",
    })).filter(a => a.t);
  }
  let settingsTimer = 0, settingsBeat = 0;

  function sanitizeSettings(s) {
    s = s || {};
    return {
      lives: s.lives === 1 ? 1 : 3,
      mode: s.mode === "fixed" ? "fixed" : "grow",
      buzz: BUZZ.hasOwnProperty(s.buzz) ? s.buzz : "soft",
      ponds: s.ponds === "shared" || s.ponds === "sync" ? s.ponds : "own",
    };
  }
  function sanitizeProg(p) {
    p = p || {};
    return {
      level: clamp(Math.floor(num(p.level, 1)), 1, 99), score: Math.floor(num(p.score, 0)),
      lives: Math.floor(num(p.lives, 0)), alive: p.alive !== false, finished: !!p.finished,
      own: !!p.own, outAt: num(p.outAt, 0), wait: !!p.wait,
    };
  }
  const players = () => (room ? room.players() : []);
  const hostId = () => { const h = players().find(p => p.isHost); return h ? h.id : null; };
  const isHost = () => !!room && room.isHost();
  const fromHost = from => { const h = hostId(); return !h || h === from; };
  const genitive = n => (/[sßxz]$/i.test(n) ? n + "’" : n + "s");

  /* ------------------------------ transport ------------------------------ */
  function wantLocal() {
    return /[?&]mp=local\b/.test(location.search) || /mp-local/.test(location.hash);
  }
  function ensureNet() {
    if (net) return net;
    const cfg = window.FJ_CONFIG || {};
    let n = null;
    // ?mp=local always uses the local test transport, even when Supabase is configured
    if (!wantLocal()) {
      try { n = FJNet.create({ transport: "auto", supabaseUrl: cfg.supabaseUrl, supabaseAnonKey: cfg.supabaseAnonKey }); }
      catch (e) { console.warn("[mp] net", e); n = null; }
    }
    if (!n && wantLocal() && location.protocol !== "file:") {
      try { n = FJNet.create({ transport: "local" }); } catch (e) { console.warn("[mp] local net", e); n = null; }
    }
    net = n || null;
    return net;
  }

  /* ------------------------------- screens ------------------------------- */
  bMp.addEventListener("click", safe(() => {
    if (!ensureNet()) { show("ovMpNA"); return; }
    inviteHint.textContent = pendingCode ? "Du wurdest in Raum " + pendingCode + " eingeladen." : "";
    const P = window.FJProfile;
    inName.value = ((P && P.name()) || lsGet(NAME_KEY) || "").slice(0, 12);
    nameErr.textContent = "";
    syncNameBtn();
    if (P && inName.value && !P.check(inName.value) && !forceName) { bNameOk.click(); return; }
    forceName = false;
    show("ovMpName");
  }));
  let forceName = false;
  bRename.addEventListener("click", () => { stopWatch(); forceName = true; bMp.click(); });
  const syncNameBtn = () => { bNameOk.disabled = !inName.value.trim(); bNameOk.style.opacity = bNameOk.disabled ? ".5" : ""; };
  inName.addEventListener("input", () => { nameErr.textContent = ""; syncNameBtn(); });
  inName.addEventListener("keydown", e => { if (e.key === "Enter") bNameOk.click(); });
  bNameOk.addEventListener("click", safe(() => {
    const n = inName.value.trim().replace(/\s+/g, " ").slice(0, 12);
    if (!n) return;
    // one name per device: the profile checks it (same rules as the leaderboard) and stores it for everything
    const P = window.FJProfile;
    if (P) {
      const err = P.check(n);
      if (err) { nameErr.textContent = err === "name_length" ? "Der Name braucht 2 bis 12 Zeichen." : "Bitte nur Buchstaben, Zahlen, Leerzeichen, - und _ verwenden."; return; }
      P.setName(n);
    } else lsSet(NAME_KEY, n);
    myName = n;
    try { net.setName(n); } catch (e) {}
    syncBadge();
    inName.blur();
    openList();
    if (pendingCode) { const c = pendingCode; pendingCode = ""; clearInviteFromUrl(); join(c); }
  }));

  function stopWatch() { if (unwatch) { try { unwatch(); } catch (e) {} unwatch = null; } }
  function openList() {
    listErr.textContent = ""; inCode.value = ""; syncCode();
    listHello.textContent = "Hallo " + myName + "!";
    renderRooms(null);
    show("ovMpList");
    stopWatch();
    try { unwatch = net.watchLobby(safe(rooms => renderRooms(rooms))); } catch (e) { console.warn("[mp] lobby", e); }
  }
  function renderRooms(rooms) {
    roomsBox.textContent = "";
    if (!rooms) { roomsBox.appendChild(el("div", { class: "mp-empty", text: "Suche Räume …" })); return; }
    const list = rooms.filter(r => r && r.public !== false).slice()
      .sort((a, b) => (a.status === "running") - (b.status === "running") || String(a.name).localeCompare(String(b.name)));
    if (!list.length) {
      roomsBox.appendChild(el("div", { class: "mp-empty" },
        ["Gerade ist kein offener Raum da.", el("br"), "Erstell einen und schick den Code an deine Freunde!"]));
      return;
    }
    list.forEach(r => {
      const running = r.status === "running", full = (r.count || 0) >= (r.max || MAX_PLAYERS);
      const b = el("button", { class: "mp-small", type: "button", text: "Beitreten" });
      if (running || full) b.disabled = true;
      b.addEventListener("click", () => join(r.code));
      roomsBox.appendChild(el("div", { class: "mp-room" }, [
        el("div", { class: "mp-ri" }, [
          el("b", { text: r.name || "Teich" }),
          el("small", null, [
            (r.hostName || "?") + " · " + (r.count || 0) + "/" + (r.max || MAX_PLAYERS) + " · ",
            el("span", { class: running ? "run" : "", text: running ? "läuft" : (full ? "voll" : "wartet") }),
          ]),
        ]),
        b,
      ]));
    });
  }
  const syncCode = () => {
    const v = inCode.value.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 4);
    if (v !== inCode.value) inCode.value = v;
    bCode.disabled = v.length !== 4;
  };
  inCode.addEventListener("input", syncCode);
  inCode.addEventListener("keydown", e => { if (e.key === "Enter" && !bCode.disabled) bCode.click(); });
  bCode.addEventListener("click", () => join(inCode.value));

  let busy = false;
  async function join(code) {
    if (busy || !code) return;
    busy = true; listErr.textContent = "";
    try {
      const r = await net.joinRoom(String(code).toUpperCase());
      stopWatch();
      enterRoom(r);
    } catch (e) {
      const c = e && e.code;
      listErr.textContent = c === "full" ? "Der Raum ist schon voll (10 Spieler)."
        : c === "running" ? "Dort läuft gerade eine Runde. Versuch es gleich nochmal."
        : c === "notfound" ? "Kein Raum mit diesem Code gefunden."
        : c === "network" ? "Keine Verbindung zum Server. Bitte nochmal versuchen."
        : "Beitreten hat nicht geklappt. Bitte nochmal versuchen.";
    } finally { busy = false; }
  }

  function openCreate() {
    stopWatch();
    createErr.textContent = "";
    inRoom.value = (genitive(myName) + " Teich").slice(0, 24);
    segVis.set(createPublic ? "1" : "0");
    show("ovMpCreate");
  }
  inRoom.addEventListener("keydown", e => { if (e.key === "Enter") bCreate.click(); });
  bCreate.addEventListener("click", async () => {
    if (busy) return;
    busy = true; createErr.textContent = "";
    try {
      const name = inRoom.value.trim().slice(0, 24) || genitive(myName) + " Teich";
      const r = await net.createRoom({ name, public: createPublic });
      enterRoom(r);
    } catch (e) {
      console.warn("[mp] create", e);
      createErr.textContent = "Raum konnte nicht erstellt werden. Bitte nochmal versuchen.";
    } finally { busy = false; }
  });

  /* ------------------------------ invitations ----------------------------- */
  // ?raum=CODE opens the game straight into that room (after asking for the nickname)
  const urlCode = (location.search.match(/[?&]raum=([A-Za-z0-9]{4})\b/) || [])[1];
  let pendingCode = urlCode ? urlCode.toUpperCase() : "";
  function inviteLink(code) {
    // the Android app runs from file://, so it links to the public website
    const base = location.protocol.startsWith("http") ? location.origin + location.pathname
      : "https://agenticbas.github.io/FrogJump/";
    return base + "?raum=" + encodeURIComponent(code) + (wantLocal() ? "&mp=local" : "");
  }
  function clearInviteFromUrl() {
    if (!urlCode || !history.replaceState) return;
    try { history.replaceState(null, "", location.pathname + (wantLocal() ? "?mp=local" : "") + location.hash); } catch (e) {}
  }
  bInvite.addEventListener("click", safe(async () => {
    if (!room) return;
    const link = inviteLink(room.code);
    const text = "Spiel mit mir Frog Jump! 🐸 Raum „" + (room.name || "Teich") + "“, Code " + room.code + ":";
    inviteMsg.textContent = "";
    if (navigator.share) {
      try { await navigator.share({ title: "Frog Jump", text, url: link }); return; }
      catch (e) { if (e && e.name === "AbortError") return; }
    }
    try { await navigator.clipboard.writeText(text + " " + link); inviteMsg.textContent = "Link kopiert – jetzt in WhatsApp einfügen!"; }
    catch (e) { inviteMsg.textContent = link; }
  }));

  /* -------------------------------- room --------------------------------- */
  let offs = [];
  function unsubscribeAll() { offs.forEach(f => { try { if (typeof f === "function") f(); } catch (e) {} }); offs = []; }
  function enterRoom(r) {
    unsubscribeAll();
    room = r; G = null; lastRanking = null; roundNo = 0; roundAch = { round: -1, items: [] };
    setOffline(false);
    syncBadge();
    ensureColor();
    offs.push(r.on("players", safe(() => { if (r === room) onPlayers(); })));
    offs.push(r.on("host", safe(() => { if (r === room) onBecameHost(); })));
    // Supabase only: {connected}. While offline the others count us as a ghost; on reconnect our
    // presence and the progress heartbeat come back by themselves.
    offs.push(r.on("connection", safe(p => { if (r === room) setOffline(!(p && p.connected)); })));
    MSG_EVENTS.forEach(ev => offs.push(r.on(ev, safe((p, from) => {
      if (r !== room || !from || (net && from === net.id)) return;
      handlers[ev](p && typeof p === "object" ? p : {}, from);
    }))));
    clearInterval(settingsBeat);
    // repeat the settings now and then, so newcomers that subscribed late still get them
    settingsBeat = setInterval(safe(() => { if (room && isHost() && !G) send("settings", settings); }), 3000);
    openRoom();
    if (isHost()) send("settings", settings);
  }
  function send(ev, payload) { if (room) { try { room.send(ev, payload); } catch (e) { console.warn("[mp] send", ev, e); } } }
  function openRoom() {
    renderRoom(); show("ovMpRoom");
    // first visit (usually via an invitation): the short animated intro on top of the waiting room
    if (!document.getElementById("hpStrip") && window.FJ && FJ.introStrip) {
      try { const s = FJ.introStrip(); if (s) document.querySelector("#ovMpRoom .card").prepend(s); } catch (e) { console.warn("[mp] intro", e); }
    }
  }
  function renderRoom() {
    if (!room) return;
    const host = isHost();
    roomTitle.textContent = room.name || "Teich";
    roomCode.textContent = room.code || "";
    const ps = players().slice().sort((a, b) => (a.joinedAt || 0) - (b.joinedAt || 0));
    playersLbl.textContent = "Spieler " + ps.length + "/" + MAX_PLAYERS;
    playersUl.textContent = "";
    ps.forEach(p => playersUl.appendChild(el("li", { class: net && p.id === net.id ? "me" : "" }, [
      el("span", { class: "mp-dot", style: "background:" + colorOf(p.color).body }),
      p.isHost ? "👑 " : null,
      ...nameParts(p.name || "?", cleanBadge(p.badge), net && p.id === net.id ? " (du)" : "")])));
    renderColors(ps);
    ratedBox.style.display = window.FJBoard && FJBoard.available && FJBoard.available() ? "" : "none";
    segLives.set(settings.lives, !host);
    segMode.set(settings.mode, !host);
    segBuzz.set(settings.buzz, !host);
    segPonds.set(settings.ponds, !host);
    segLook.set(getLook(), false);
    lookBox.style.display = settings.ponds === "own" ? "none" : "";
    buzzHint.textContent = BUZZ[settings.buzz]
      ? "Ein Geist ganz nah am Führenden kann ihn erschrecken: " + secs(BUZZ[settings.buzz].ms) + " lang kein Sprung."
      : "Geister können nur blaue Punkte wegfressen.";
    pondsHint.textContent = settings.ponds === "shared"
      ? "Alle im selben Level hüpfen auf demselben Teich und sehen sich."
      : settings.ponds === "sync"
        ? "Alle auf einem Teich. Wer den Stern hat, wartet, bis alle das Level geschafft haben – dann geht es gemeinsam weiter."
        : "Jeder hat seinen eigenen Teich (gleiche Blätter für alle).";
    bStart.style.display = host ? "" : "none";
    document.getElementById("ovMpRoom").classList.toggle("guest", !host);
    const SET_NAMES = { grow: "Wachsend", fixed: "Klassisch", own: "Jeder eigener Teich", shared: "Gemeinsamer Teich", sync: "Zusammen",
      off: "Erschrecken aus", soft: "Erschrecken sanft", normal: "Erschrecken normal" };
    guestSum.textContent = [settings.lives + " Leben", SET_NAMES[settings.mode],
      SET_NAMES[settings.ponds], SET_NAMES[settings.buzz]].filter(Boolean).join(" · ");
    bStart.disabled = ps.length < 1;
    const hn = (ps.find(p => p.isHost) || {}).name;
    roomWait.textContent = host
      ? (ps.length < 2 ? "Schick den Code an deine Freunde. Du kannst auch allein starten." : "Alle da? Dann los!")
      : "Warte, bis " + (hn || "der Host") + " startet …";
  }
  // colour picker: colours of the others are greyed out
  function renderColors(ps) {
    const mine = net ? net.color : -1;
    const taken = new Set(ps.filter(p => !net || p.id !== net.id).map(p => p.color));
    colorBox.textContent = "";
    COLORS.forEach((c, i) => colorBox.appendChild(el("button", {
      type: "button", class: i === mine ? "on" : "", title: c.name, "aria-label": c.name,
      style: "background:" + c.body, onclick: () => pickColor(i),
    })));
    colorBox.querySelectorAll("button").forEach((b, i) => { b.disabled = taken.has(i) && i !== mine; });
  }
  function pickColor(i) {
    if (!net || !room || G) return;
    if (players().some(p => p.id !== net.id && p.color === i)) return;
    lsSet("frogjump.mpColor", String(i));
    net.setColor(i);
    renderRoom();
  }
  // Pick a free colour: the saved favourite if nobody else has it, else the first free one.
  // Two players with the same colour (both picked at once): the one who joined first keeps it.
  function ensureColor() {
    if (!net || !room) return;
    const ps = players(), meP = ps.find(p => p.id === net.id);
    const myJoin = meP ? meP.joinedAt || 0 : Infinity;
    const blocked = new Set(ps.filter(p => p.id !== net.id && p.color >= 0 &&
      ((p.joinedAt || 0) < myJoin || ((p.joinedAt || 0) === myJoin && p.id < net.id))).map(p => p.color));
    const others = new Set(ps.filter(p => p.id !== net.id).map(p => p.color));
    let c = net.color;
    if (c < 0 || c >= COLORS.length || blocked.has(c)) {
      const fav = parseInt(lsGet("frogjump.mpColor"), 10);
      c = fav >= 0 && fav < COLORS.length && !others.has(fav) ? fav : COLORS.findIndex((_, i) => !others.has(i));
      if (c < 0) c = 0;
    }
    if (c !== net.color) net.setColor(c);
  }
  function hostSet(key, v) {
    if (!isHost()) return;
    settings = sanitizeSettings(Object.assign({}, settings, { [key]: v }));
    renderRoom();
    send("settings", settings);
  }
  function onPlayers() {
    if (!G) ensureColor();
    if (G) {
      const ids = new Set(players().map(p => p.id));
      G.roster.forEach((info, id) => { info.gone = !ids.has(id); });
      update();
    } else if (document.getElementById("ovMpRoom").classList.contains("show")) {
      renderRoom();
    } else if (document.getElementById("ovMpEnd").classList.contains("show")) {
      renderEnd();     // the host may have changed (no "host lost" event: re-check isHost())
    }
    if (isHost() && !G) {
      clearTimeout(settingsTimer);
      settingsTimer = setTimeout(() => { if (room && isHost()) send("settings", settings); }, 150);
    }
  }
  function onBecameHost() {
    if (G) { if (!G.ended) checkEnd(); else renderEnd(); }
    else if (document.getElementById("ovMpEnd").classList.contains("show")) renderEnd();
    else { renderRoom(); send("settings", settings); }
  }

  bStart.addEventListener("click", safe(() => {
    if (!isHost() || G) return;
    roundNo++;
    const seed = Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
    try { room.setStatus("running"); } catch (e) {}
    const rid = uuid4();
    const msg = { seed, settings, round: roundNo, rid };
    send("start", msg);
    beginRound(seed, roundNo, rid);
    // once more for anyone whose subscription came late (duplicates of the same round are ignored)
    const g = G;
    setTimeout(() => { if (G === g && !g.ended) send("start", msg); }, 1500);
  }));
  bAgain.addEventListener("click", safe(() => {
    if (!isHost()) return;
    backToRoom();
    try { room.setStatus("waiting"); } catch (e) {}
    send("lobby", { round: roundNo });
    send("settings", settings);
  }));

  function leaveRoom() {
    endRound();
    stopFJ();
    clearInterval(settingsBeat); clearTimeout(settingsTimer);
    const r = room; room = null;
    unsubscribeAll(); setOffline(false);
    if (r) { try { r.leave(); } catch (e) {} }
    stopWatch();
    show("ovMenu");
  }
  function backToRoom() {
    endRound();
    stopFJ();
    openRoom();
  }
  function stopFJ() {
    try { if (FJ.hideSpectator) FJ.hideSpectator(); } catch (e) {}
    try { if (!FJ.isMultiplayer || FJ.isMultiplayer()) FJ.stopMultiplayer(); } catch (e) { console.warn("[mp] stop", e); }
  }

  function setOffline(off) {
    document.body.classList.toggle("mp-offline", !!off);
    offlineNote.style.display = off ? "" : "none";
  }

  /* ---------------------------- game messages ---------------------------- */
  const handlers = {
    settings(p, from) {
      if (!fromHost(from) || isHost()) return;
      settings = sanitizeSettings(p);
      if (!G) renderRoom();
    },
    start(p, from) {
      if (!fromHost(from) || typeof p.seed !== "string" || !p.seed) return;
      const r = Math.floor(num(p.round, 0));
      if (G && G.round === r && !G.ended) return;
      settings = sanitizeSettings(p.settings);
      roundNo = r;
      beginRound(p.seed, r, typeof p.rid === "string" && /^[0-9a-f-]{36}$/.test(p.rid) ? p.rid : null);
    },
    progress(p, from) {
      if (!G || !G.roster.has(from)) return;
      G.prog[from] = sanitizeProg(p);
      update();
    },
    snap(p, from) {
      if (!G) return;
      if (!(p.cols > 0 && p.rows > 0 && p.cols <= 64 && p.rows <= 64) || typeof p.cells !== "string") return;
      if (!shared()) { if (G.ghost && from === G.leaderId) G.snap = p; return; }
      const lv = Math.floor(num(p.level, 0));
      if (from !== ownerOf(lv)) return;
      const me = G.prog[net.id];
      if (!G.ghost && me && lv === me.level && FJ.role && FJ.role() === "follower") { try { FJ.applyPondSnap(p); } catch (e) {} }
      if (G.ghost && lv === leaderLevel()) G.snap = Object.assign({}, p, { noFrog: true });   // frogs come as peers
      if (!G.ghost && me && me.wait && lv === me.level - 1) G.wsnap = Object.assign({}, p, { noFrog: true });
    },
    frog(p, from) {
      if (!G || !G.roster.has(from)) return;
      const x = num(p.x, NaN), y = num(p.y, NaN);
      if (!isFinite(x) || !isFinite(y)) return;
      G.frogs.set(from, { level: Math.floor(num(p.level, 0)), x, y, dir: String(p.dir || "up"), on: !!p.on, t: now() });
    },
    pop(p, from) {
      // a follower changed the shared pond I simulate
      if (!G || G.ended || !G.roster.has(from) || !FJ.role || FJ.role() !== "owner") return;
      try { FJ.applyPondOp(p); } catch (e) {}
    },
    ghost(p, from) {
      if (!G || !G.roster.has(from)) return;
      const x = num(p.x, NaN), y = num(p.y, NaN);
      if (!isFinite(x) || !isFinite(y)) return;
      const g = G.ghosts.get(from), t = now();
      if (g) { const k = Math.min(1, (t - g.t) / 130); g.px = g.px + (g.x - g.px) * k; g.py = g.py + (g.y - g.py) * k; g.x = x; g.y = y; g.t = t; }
      else G.ghosts.set(from, { x, y, px: x, py: y, t });
    },
    act(p, from) {
      if (!G || G.ended || !G.roster.has(from)) return;
      const pr = G.prog[from];
      if (!pr || active(pr)) return;              // only ghosts may act
      if (!activeGhosts().includes(from)) return; // and only the (max. 5) active ones
      if (p.type === "eat") {
        if (!handlesEat()) return;
        const x = Math.round(num(p.x, -1)), y = Math.round(num(p.y, -1));
        if (x < 0 || y < 0 || x > 63 || y > 63) return;
        let ok = false;
        try { ok = FJ.applyGhostAction({ type: "eat", x, y }) !== false; } catch (e) {}
        if (ok) send("ate", { by: from, x, y });
      } else if (p.type === "buzz") {
        const b = BUZZ[G.settings.buzz];
        if (!amLeader() || !b || now() < G.buzzEnd) return;
        let f = null; try { f = FJ.frog(); } catch (e) {}
        const gx = num(p.x, NaN), gy = num(p.y, NaN);
        if (!f || !isFinite(gx) || !isFinite(gy) || Math.hypot(gx - f.x, gy - f.y) > BUZZ_RANGE + BUZZ_SLACK) return;
        let done = false;
        try { done = FJ.applyGhostAction({ type: "buzz", ms: b.ms }) !== false; } catch (e) {}
        if (!done) return;
        const cd = buzzCooldown(b);
        G.buzzEnd = now() + cd;
        send("buzzed", { until: Date.now() + cd, left: cd, by: from, ms: b.ms });
        renderGhostButtons();
      }
    },
    buzzed(p, from) {
      if (!G || !G.roster.has(from)) return;
      // device clocks differ: prefer the relative "left", fall back to the absolute time
      const left = clamp(num(p.left, num(p.until, 0) - Date.now()), 0, 30000);
      G.buzzEnd = Math.max(G.buzzEnd, now() + left);
      renderGhostButtons();
      if (G.ghost && p.by) {
        if (p.by === net.id) G.stats.scares++;
        try { if (FJ.ghostFeedback) FJ.ghostFeedback({ kind: "buzz", ms: num(p.ms, 800), mine: p.by === net.id }); } catch (e) {}
      }
    },
    ate(p, from) {
      if (!G || !G.ghost || !G.roster.has(from)) return;
      if (p.by === net.id) G.stats.eats++;
      try { if (FJ.ghostFeedback) FJ.ghostFeedback({ kind: "eat", x: num(p.x, -1), y: num(p.y, -1), mine: p.by === net.id }); } catch (e) {}
    },
    end(p, from) {
      if (!fromHost(from) || !G || !Array.isArray(p.ranking)) return;
      showEnd(p.ranking.slice(0, MAX_PLAYERS).map(e => ({
        id: String(e.id || ""), name: String(e.name || "?").slice(0, 12),
        level: Math.floor(num(e.level, 1)), score: Math.floor(num(e.score, 0)),
      })));
    },
    ach(p, from) {
      const r = Math.floor(num(p.round, -1)), list = cleanAchList(p.list);
      if (r !== roundNo || !list.length) return;
      addRoundAch(r, from, list);
      if (document.getElementById("ovMpEnd").classList.contains("show")) renderEnd();
    },
    lobby(p, from) {
      if (!fromHost(from) || isHost()) return;
      backToRoom();
    },
  };

  /* -------------------------------- round -------------------------------- */
  const active = pr => pr.alive && !pr.finished;
  const amLeader = () => !!G && !!net && G.leaderId === net.id && !G.ghost;
  const shared = () => !!G && (G.settings.ponds === "shared" || G.settings.ponds === "sync");
  // "together": one pond, the next level starts only when every active player has cleared the current one
  const sync = () => !!G && G.settings.ponds === "sync";
  const waiting = pr => !!pr && active(pr) && !!pr.wait;
  // together mode: who is still playing the level I am waiting behind (names for the waiting note)
  function stillPlaying(level) {
    const out = [];
    G.roster.forEach((info, id) => { const p = G.prog[id]; if (!info.gone && p && active(p) && p.level < level) out.push(info.name); });
    return out;
  }
  // together mode: everybody still in the round has reached my level -> start it
  function checkRelease() {
    if (!sync() || G.ghost || !FJ.waiting) return;
    const lv = FJ.waiting();
    if (!lv || stillPlaying(lv).length) return;
    try { if (FJ.hideSpectator) FJ.hideSpectator(); } catch (e) {}
    G.wsnap = null; G.watching = false;
    try { FJ.releaseLevel(lv); } catch (e) {}
  }
  const leaderLevel = () => { const p = G && G.leaderId ? G.prog[G.leaderId] : null; return p ? p.level : 0; };
  // shared ponds: the player who simulates a level (claims "own"; on a tie the smaller id wins)
  function ownerOf(level, excludeMe) {
    let best = null;
    G.roster.forEach((info, id) => {
      const p = G.prog[id];
      if (info.gone || !p || !active(p) || !p.own || p.level !== level || (excludeMe && id === net.id)) return;
      if (best === null || id < best) best = id;
    });
    return best;
  }
  function pondRole(level) { return G && shared() && ownerOf(level, true) ? "follower" : "owner"; }
  // eat requests go to whoever simulates the pond the leader is on
  function handlesEat() {
    if (!shared()) return amLeader();
    const me = G.prog[net.id];
    return !G.ghost && !!me && me.level === leaderLevel() && FJ.role && FJ.role() === "owner";
  }
  // dead/finished players, earliest first; only the first MAX_GHOSTS are bee ghosts
  function activeGhosts() {
    const out = [];
    G.roster.forEach((info, id) => { const p = G.prog[id]; if (!info.gone && p && !active(p)) out.push([p.outAt || Infinity, id]); });
    return out.sort((a, b) => a[0] - b[0] || (a[1] < b[1] ? -1 : 1)).slice(0, MAX_GHOSTS).map(e => e[1]);
  }
  const amActiveGhost = () => !!G && G.ghost && activeGhosts().includes(net.id);
  // where the leader's frog is, as a ghost sees it (own ponds: leader's snapshot; shared: its frog message)
  function leaderFrogPos() {
    if (!G || !G.leaderId) return null;
    if (shared()) { const f = G.frogs.get(G.leaderId); return f ? [f.x, f.y] : null; }
    return G.snap && Array.isArray(G.snap.frog) ? [G.snap.frog[0], G.snap.frog[1]] : null;
  }
  function inBuzzRange() {
    const f = leaderFrogPos();
    return !!f && G.my.x >= 0 && Math.hypot(G.my.x - f[0], G.my.y - f[1]) <= BUZZ_RANGE;
  }
  const buzzCooldown = b => Math.round(b.cd * (1 + BUZZ_PER_GHOST * Math.max(0, activeGhosts().length - 1)));
  // shared ponds: settle who simulates my level (two owners -> smaller id stays; no owner -> smallest follower takes over)
  function settleRole() {
    if (!shared() || G.ghost || !FJ.role) return;
    const me = net.id, p = G.prog[me], role = FJ.role();
    if (!p || !active(p) || !role) return;
    if (role === "owner") {
      const other = ownerOf(p.level, true);
      if (other && other < me) { try { FJ.setPondRole("follower"); } catch (e) {} }
    } else if (!ownerOf(p.level, true)) {
      let first = me;
      G.roster.forEach((info, id) => { const q = G.prog[id]; if (!info.gone && q && active(q) && q.level === p.level && id < first) first = id; });
      if (first === me) { try { FJ.setPondRole("owner"); } catch (e) {} }
    }
  }

  function uuid4() {
    const b = new Uint8Array(16); crypto.getRandomValues(b); b[6] = (b[6] & 15) | 64; b[8] = (b[8] & 63) | 128;
    const h = [...b].map(x => x.toString(16).padStart(2, "0")).join("");
    return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
  }
  function beginRound(seed, round, rid) {
    endRound();
    try { if (FJ.isMultiplayer && FJ.isMultiplayer()) FJ.stopMultiplayer(); } catch (e) {}
    const me = net.id;
    const roster = new Map();
    syncBadge();
    players().forEach((p, i) => roster.set(p.id, { name: String(p.name || "?").slice(0, 12), gone: false, badge: cleanBadge(p.badge),
      color: p.color >= 0 && p.color < COLORS.length ? p.color : i % COLORS.length }));
    if (!roster.has(me)) roster.set(me, { name: myName, gone: false, color: Math.max(0, net.color) });
    roster.get(me).badge = myBadge();
    roundAch = { round, items: roundAch.round === round ? roundAch.items : [] };
    if (net.color >= 0) roster.get(me).color = net.color;
    const prog = {};
    roster.forEach((_, id) => { prog[id] = { level: 1, score: 0, lives: settings.lives, alive: true, finished: false }; });
    const g = G = {
      round, seed, settings: Object.assign({}, settings), roster, prog, rid: rid || null, t0: now(),
      leaderId: null, wasLeader: false, ghost: false, ended: false,
      snap: null, ghosts: new Map(), frogs: new Map(), frogSent: "", frogAt: 0,
      stats: { scares: 0, eats: 0 }, eatTry: new Map(), wsnap: null, watching: false,
      my: { x: -1, y: -1, sentX: NaN, sentY: NaN, sentAt: 0 },
      buzzEnd: 0, lastProg: 0, progTimer: 0, tick: 0, raf: 0, endTimer: 0, rankKey: "", lastFrame: now(),
    };
    hideAll();
    document.body.classList.add("mp-game");
    document.body.classList.toggle("mp-shared", g.settings.ponds !== "own");
    renderLookBtn();
    if (document.body.classList.contains("mp-ghost")) { document.body.classList.remove("mp-ghost"); relayout(); }
    bBuzz.style.display = BUZZ[g.settings.buzz] ? "" : "none";
    renderBar();
    relayout();
    // 3-2-1 so that everybody really starts together
    countdown(g, () => {
      FJ.startMultiplayer({
        seed, mode: g.settings.mode, lives: g.settings.lives, shared: g.settings.ponds !== "own", sync: g.settings.ponds === "sync",
        color: roster.get(me).color,
        pondRole: lv => (G === g ? pondRole(lv) : "owner"),
        onPondOp: safe(op => { if (G === g) send("pop", op); }),
        onProgress: safe(p => { if (G === g) onMyProgress(p); }),
        onDead: safe(() => { if (G === g) onMyOut("dead"); }),
        onFinished: safe(() => { if (G === g) onMyOut("finished"); }),
      });
      relayout();
    });
    g.tick = setInterval(safe(() => { if (G === g) tick(); }), TICK_MS);
    const loop = t => { if (G !== g || g.ended) return; safe(frame)(t); g.raf = requestAnimationFrame(loop); };
    g.raf = requestAnimationFrame(loop);
    update();
    sendProgress(true);
  }

  // stop the round's timers and visuals; the round's result stays in lastRanking
  function beep(freq) {
    try { if (typeof Sound !== "undefined") { Sound.init(); Sound.tone(freq, 0.12, "triangle", 0.1); } } catch (e) {}
  }
  function countdown(g, done) {
    let n = Math.round(COUNTDOWN_MS / 1000);
    const show = text => { countdownEl.textContent = ""; countdownEl.appendChild(el("span", { text })); };
    const step = safe(() => {
      if (G !== g || g.ended) { countdownEl.classList.remove("show"); return; }
      if (n <= 0) {
        show("Los!"); beep(880);
        setTimeout(() => { if (countdownEl.textContent === "Los!") countdownEl.classList.remove("show"); }, 700);
        done();
        return;
      }
      show(String(n)); beep(520); n--;
      g.countTimer = setTimeout(step, 1000);
    });
    countdownEl.classList.add("show");
    step();
  }

  function endRound() {
    const g = G;
    if (!g) return;
    g.ended = true;
    clearTimeout(g.countTimer); countdownEl.classList.remove("show");
    clearInterval(g.tick); clearTimeout(g.progTimer); clearTimeout(g.endTimer); cancelAnimationFrame(g.raf);
    try { FJ.setLeader(false); } catch (e) {}
    try { FJ.setGhosts([]); } catch (e) {}
    try { if (FJ.setPeers) FJ.setPeers([]); } catch (e) {}
    try { if (FJ.setGhostAid) FJ.setGhostAid(null); } catch (e) {}
    hideIntro();
    waitNote.style.display = "none";
    try { if (g.watching && FJ.hideSpectator) FJ.hideSpectator(); } catch (e) {}
    G = null;
    held.clear(); drag = null;
    document.body.classList.remove("mp-game", "mp-ghost", "mp-shared");
    relayout();
  }

  function onMyProgress(p) {
    const me = net.id, prev = G.prog[me], cur = sanitizeProg(p);
    if (G.ghost) { cur.alive = prev.alive; cur.finished = prev.finished; cur.outAt = prev.outAt; cur.own = false; }   // stays a ghost
    G.prog[me] = cur;
    const important = !prev || prev.alive !== cur.alive || prev.finished !== cur.finished || prev.level !== cur.level || prev.lives !== cur.lives;
    sendProgress(important);
    update();
  }
  function onMyOut(kind) {
    const pr = G.prog[net.id];
    if (kind === "dead") pr.alive = false; else pr.finished = true;
    if (kind === "dead") pr.lives = 0;
    pr.outAt = Date.now();
    becomeGhost();
    sendProgress(true);
    update();
  }
  function sendProgress(force) {
    const g = G; if (!g) return;
    const t = now(), wait = g.lastProg + PROGRESS_GAP - t;
    const doSend = () => { if (G !== g) return; g.progTimer = 0; g.lastProg = now(); send("progress", g.prog[net.id]); };
    if (force || wait <= 0) { clearTimeout(g.progTimer); doSend(); }
    else if (!g.progTimer) g.progTimer = setTimeout(doSend, wait);
  }

  function computeLeader() {
    let best = null, bp = null;
    // together mode: players waiting for the others don't lead, as long as somebody still plays
    let skipWait = false;
    if (sync()) G.roster.forEach((info, id) => { const p = G.prog[id]; if (!info.gone && p && active(p) && !p.wait) skipWait = true; });
    G.roster.forEach((info, id) => {
      const p = G.prog[id];
      if (info.gone || !p || !active(p) || (skipWait && p.wait)) return;
      if (!bp || p.level > bp.level || (p.level === bp.level && (p.score > bp.score || (p.score === bp.score && id < best)))) { best = id; bp = p; }
    });
    return best;
  }
  function ghostIds() { return activeGhosts().filter(id => id !== G.leaderId); }

  function update() {
    if (!G) return;
    const lead = computeLeader();
    if (lead !== G.leaderId) {
      G.leaderId = lead;
      G.snap = null;              // wait for the new leader's pond
    }
    const leaderNow = amLeader();
    if (leaderNow !== G.wasLeader) {
      G.wasLeader = leaderNow;
      try { FJ.setLeader(leaderNow); } catch (e) {}
      if (!leaderNow) { try { FJ.setGhosts([]); } catch (e) {} }
    }
    settleRole();
    checkRelease();
    renderBar();
    renderWait();
    if (isHost()) checkEnd();
  }

  function checkEnd() {
    const g = G;
    if (!g || g.ended || g.endTimer) return;
    let done = true;
    g.roster.forEach((info, id) => { const p = g.prog[id]; if (!info.gone && p && active(p)) done = false; });
    if (!done) return;
    // short pause, so the last fall can be seen; then re-check
    g.endTimer = setTimeout(safe(() => {
      g.endTimer = 0;
      if (G !== g || g.ended || !isHost()) return;
      let still = true;
      g.roster.forEach((info, id) => { const p = g.prog[id]; if (!info.gone && p && active(p)) still = false; });
      if (!still) return;
      const ranking = rankingOf(g);
      send("end", { ranking });
      showEnd(ranking);
    }), 900);
  }
  function rankingOf(g) {
    const list = [];
    g.roster.forEach((info, id) => { const p = g.prog[id] || {}; list.push({ id, name: info.name, level: p.level || 1, score: p.score || 0 }); });
    return list.sort((a, b) => b.level - a.level || b.score - a.score || (a.id < b.id ? -1 : 1));
  }

  let lastRated = null;   // { state: "wait"|"done"|"off", results: { sid: {...} }, badges: [...] }
  let lastBadges = new Map();
  function showEnd(ranking) {
    lastRanking = ranking;
    lastRated = null;
    const g = G;
    if (g) {
      lastBadges = new Map();
      g.roster.forEach((info, id) => lastBadges.set(id, info.badge || null));
      // local achievements for this round, once per round; the list goes to everybody for the end screen
      if (!g.achDone && window.FJ && typeof FJ.achRound === "function") {
        g.achDone = true;
        let list = [];
        try {
          const place = Math.max(1, ranking.findIndex(e => e.id === net.id) + 1);
          list = cleanAchList(FJ.achRound({ players: ranking.length, place, host: isHost(), ghostHits: g.stats.scares, ate: g.stats.eats }));
        } catch (e) { console.warn("[mp] achRound", e); }
        if (list.length) {
          addRoundAch(g.round, net.id, list);
          send("ach", { round: g.round, list });
        }
      }
    }
    if (g && g.rid && ratingOn()) {
      // my own view of the order; if the host's list differs, I report mine (a host cannot fake the order alone)
      const mine = rankingOf(g).map(e => e.id), host = ranking.map(e => e.id);
      const order = mine.join() === host.join() ? host : mine;
      const p = g.prog[net.id] || {};
      lastRated = { state: "wait", results: {}, badges: [] };
      submitRating(g.rid, {
        rid: g.rid, sid: net.id, name: myName, order,
        stats: { level: p.level || 1, score: p.score || 0, scares: g.stats.scares, eats: g.stats.eats },
        duration: (now() - g.t0) / 1000,
      });
    }
    endRound();
    renderEnd();
    show("ovMpEnd");
  }
  function addRoundAch(round, id, list) {
    if (round !== roundAch.round) roundAch = { round, items: [] };
    const known = G && G.roster.get(id), r = (lastRanking || []).find(e => e.id === id), p = players().find(x => x.id === id);
    const who = net && id === net.id ? "Du" : ((known && known.name) || (r && r.name) || (p && p.name) || "?");
    roundAch.items = roundAch.items.filter(x => x.id !== id).concat([{ id, who, list }]);
  }
  async function submitRating(rid, o) {
    const mark = lastRated;
    let res = null;
    lsSet("frogjump.mpRated", "1");
    try { res = await FJBoard.mpSubmit(o); } catch (e) {}
    if (lastRated !== mark) return;
    if (!res || !res.ok) { lastRated.state = "off"; lastRated.reason = res && res.error; renderEnd(); return; }
    for (const wait of [3500, 3500, 5000, 8000]) {
      await new Promise(r => setTimeout(r, wait));
      if (lastRated !== mark) return;
      let f = null;
      try { f = await FJBoard.mpFinalize(rid); } catch (e) {}
      if (f && f.done) {
        (f.results || []).forEach(r => { lastRated.results[r.sid] = r; });
        lastRated.badges = (f.badges || []).filter(b => b.sid === net.id).map(b => b.badge);
        lastRated.state = lastRated.results[net.id] ? "done" : "off";
        renderEnd();
        return;
      }
    }
    lastRated.state = "off"; lastRated.reason = "few"; renderEnd();
  }
  function renderEnd() {
    const ranking = lastRanking || [];
    endTable.textContent = "";
    const medals = ["🥇", "🥈", "🥉"];
    const rated = lastRated && lastRated.state === "done" ? lastRated.results : null;
    ranking.forEach((e, i) => {
      const tr = el("tr", { class: (net && e.id === net.id ? "me " : "") + (i < 3 ? "mp-top" : "") });
      [medals[i] || (i + 1) + ".", e.name + (net && e.id === net.id ? " (du)" : ""), "Lv " + e.level, fmt(e.score)].forEach((v, k) => {
        if (k === 1) tr.appendChild(el("td", { class: "mp-n" }, nameParts(e.name, lastBadges.get(e.id), net && e.id === net.id ? " (du)" : "")));
        else tr.appendChild(el("td", { class: k === 3 ? "s" : "", text: v }));
      });
      if (rated) {
        const r = rated[e.id], td = el("td", { class: "elo" });
        if (r) {
          const d = r.delta | 0;
          td.append(String(r.after) + " ", el("b", { class: d >= 0 ? "up" : "down", text: (d >= 0 ? "+" : "") + d }));
        }
        tr.appendChild(td);
      }
      endTable.appendChild(tr);
    });
    endBadges.textContent = "";
    endBadges.style.display = "none";
    if (lastRated) {
      const r = lastRated.results[net && net.id];
      let txt = "";
      if (lastRated.state === "wait") txt = "🏅 Wertung wird berechnet …";
      else if (lastRated.state === "done" && r) {
        const t = FJBoard.tier(r.after, r.rounds);
        txt = "🏅 Deine Wertung: " + r.after + " (" + (r.delta >= 0 ? "+" : "") + r.delta + ") · " + t.icon + " " + t.name
          + (t.placed ? "" : " (" + r.rounds + "/" + FJBoard.PLACED + " Runden bis zur Saisonliste)");
      } else if (lastRated.state === "off") {
        txt = lastRated.reason === "short" ? "🏅 Runde zu kurz für die Wertung (mind. 30 s)."
          : lastRated.reason === "few" ? "🏅 Nicht gewertet: Es braucht mindestens 2 Spieler mit Wertung."
          : "🏅 Diese Runde wurde nicht gewertet.";
      }
      endBadges.append(txt);
      for (const b of lastRated.badges || []) { const m = FJBoard.badge(b); endBadges.append(el("br"), "Neues Abzeichen: " + m[0] + " " + m[1]); }
      endBadges.style.display = txt ? "" : "none";
    }
    endAch.textContent = "";
    const items = roundAch.round === roundNo ? roundAch.items : [];
    endAch.style.display = items.length ? "" : "none";
    if (items.length) {
      endAch.appendChild(el("div", { class: "h", text: "🎉 Neu freigeschaltet" }));
      items.slice().sort((a, b) => (b.who === "Du") - (a.who === "Du")).forEach(x => x.list.forEach(a =>
        endAch.appendChild(el("div", {}, [el("b", { text: x.who + ": " }), a.icon + " " + a.t + (a.tier ? " · " + a.tier : "")]))));
    }
    const host = isHost();
    bAgain.style.display = host ? "" : "none";
    endWait.textContent = host ? "" : "Warte auf den Host für die nächste Runde …";
    endWait.style.display = host ? "none" : "";
  }

  /* ------------------------------ in-game bar ---------------------------- */
  function renderBar() {
    if (!G) return;
    const me = net.id;
    const rows = [];
    G.roster.forEach((info, id) => rows.push({ id, info, p: G.prog[id] || { level: 1, score: 0, alive: true } }));
    rows.sort((a, b) => b.p.level - a.p.level || b.p.score - a.p.score || (a.id < b.id ? -1 : 1));
    const key = rows.map(r => [r.id, r.info.gone, r.p.level, r.p.score, r.p.alive, r.p.finished, waiting(r.p)].join(",")).join("|") + "#" + G.leaderId + G.ghost + amActiveGhost() + G.settings.buzz;
    if (key !== G.rankKey) {
      G.rankKey = key;
      rankBox.textContent = "";
      rows.forEach(r => {
        const lead = r.id === G.leaderId;
        const icon = lead ? "🏆" : r.info.gone ? "📴" : r.p.finished ? "🏁" : !r.p.alive ? "👻" : waiting(r.p) ? "⏳" : "";
        rankBox.appendChild(el("div", { class: "chip" + (r.id === me ? " me" : "") + (lead ? " lead" : "") + (active(r.p) ? "" : " out") }, [
          icon ? el("span", { text: icon }) : null, el("span", { class: "mp-dot", style: "background:" + colorOf(r.info.color).body }),
          ...nameParts(r.info.name, r.info.badge),
          el("span", { class: "v", text: "L" + r.p.level + " · " + fmt(r.p.score) }),
        ]));
      });
    }
    if (G.ghost) {
      const lead = G.leaderId ? G.roster.get(G.leaderId) : null;
      ghostLbl.textContent = "";
      if (!lead) ghostLbl.append("👻 Alle sind raus – gleich gibt es die Rangliste.");
      else if (!amActiveGhost()) ghostLbl.append("👀 Alle " + MAX_GHOSTS + " Geisterplätze sind belegt – du schaust ", el("b", { text: lead.name }), " zu.");
      else {
        const b = BUZZ[G.settings.buzz];
        ghostLbl.append("👻 Flieg zu ", el("b", { text: lead.name }), ". ");
        const pc = !document.body.classList.contains("touch");
        if (pc) ghostLbl.append("Fliegen mit den Pfeiltasten. ");
        if (b) ghostLbl.append("Ganz nah dran: 🐝 ", el("b", { text: "Erschrecken" }), " – " + secs(b.ms) + " kein Sprung. ");
        ghostLbl.append("🔵 Über blaue Punkte fliegen: ", el("b", { text: "gefressen" }), ".");
      }
      // big screens: the same in short lines next to the buttons
      gHint.textContent = "";
      if (!lead || !amActiveGhost()) gHint.append(...Array.from(ghostLbl.cloneNode(true).childNodes));
      else {
        const b = BUZZ[G.settings.buzz];
        gHint.append(el("div", { class: "h" }, ["👻 Flieg zu ", el("b", { text: lead.name }), "!"]),
          el("div", { text: "⌨️ Pfeiltasten: fliegen" }),
          b ? el("div", { text: "🐝 Ganz nah dran erschrecken: " + secs(b.ms) + " kein Sprung" }) : null,
          el("div", { text: "🔵 Über blaue Punkte fliegen: weg sind sie" }));
      }
      renderGhostButtons();
    }
  }
  function renderGhostButtons() {
    if (!G || !G.ghost) return;
    const noLeader = !G.leaderId || !amActiveGhost();
    bEat.disabled = pEat.disabled = kEat.disabled = noLeader;
    if (!BUZZ[G.settings.buzz]) { bBuzz.style.display = "none"; pBuzz.style.visibility = "hidden"; kBuzz.style.display = "none"; return; }
    const left = G.buzzEnd - now(), near = inBuzzRange();
    const word = left > 0 ? Math.ceil(left / 1000) + " s" : near ? "Erschrecken" : "Näher ran";
    if (bBuzz.textContent !== "🐝 " + word) bBuzz.textContent = "🐝 " + word;
    for (const b of [pBuzz, kBuzz]) { const t = b.querySelector(".t"); if (t.textContent !== word) t.textContent = word; }
    bBuzz.disabled = pBuzz.disabled = kBuzz.disabled = noLeader || left > 0 || !near;
    for (const b of [bBuzz, pBuzz, kBuzz]) b.classList.toggle("ready", !b.disabled);
  }
  function flash(b) { b.classList.add("flash"); setTimeout(() => b.classList.remove("flash"), 180); }
  bEat.addEventListener("click", safe(() => {
    if (!G || !amActiveGhost() || !G.leaderId || G.my.x < 0) return;
    send("act", { type: "eat", x: Math.round(G.my.x), y: Math.round(G.my.y) });
    flash(bEat); flash(pEat); flash(kEat);
  }));
  kEat.addEventListener("click", () => bEat.click());
  kBuzz.addEventListener("click", () => bBuzz.click());
  // the d-pad copies just press the bar buttons (one code path)
  pEat.addEventListener("click", () => bEat.click());
  pBuzz.addEventListener("click", () => bBuzz.click());
  bBuzz.addEventListener("click", safe(() => {
    if (!G || !amActiveGhost() || !G.leaderId || !BUZZ[G.settings.buzz] || now() < G.buzzEnd || !inBuzzRange()) return;
    send("act", { type: "buzz", x: Math.round(G.my.x * 100) / 100, y: Math.round(G.my.y * 100) / 100 });
    flash(bBuzz); flash(pBuzz); flash(kBuzz);
  }));

  /* ------------------------------ ghost mode ----------------------------- */
  function becomeGhost() {
    if (G.ghost) return;
    G.ghost = true; G.wasLeader = false;
    try { FJ.setLeader(false); } catch (e) {}
    try { FJ.setGhosts([]); } catch (e) {}
    document.body.classList.add("mp-ghost");
    G.rankKey = "";
    renderBar();
    relayout();
    try { if (FJ.setGhostAid) FJ.setGhostAid({ range: BUZZ[G.settings.buzz] ? BUZZ_RANGE : 0 }); } catch (e) {}
    showGhostIntro();
  }

  // held directions from keys and d-pad (the game itself ignores input while spectating)
  const held = new Map();   // source -> dir
  const DIRV = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] };
  const KEYS = { ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right", w: "up", s: "down", a: "left", d: "right" };
  const ghostInput = () => !!G && G.ghost && !G.ended && !document.querySelector(".overlay.show");
  window.addEventListener("keydown", e => {
    if (!ghostInput()) return;
    const d = KEYS[e.key] || KEYS[String(e.key).toLowerCase()];
    if (d) held.set("k:" + e.key.toLowerCase(), d);
    else if (e.key === "e" || e.key === "E" || e.key === "Enter") bEat.click();
    else if (e.key === "b" || e.key === "B" || e.key === " ") { e.preventDefault(); bBuzz.click(); }
  });
  window.addEventListener("keyup", e => { held.delete("k:" + String(e.key).toLowerCase()); });
  window.addEventListener("blur", () => held.clear());
  document.querySelectorAll(".dpad button[data-dir]").forEach(b => {
    const id = "p:" + b.dataset.dir;
    b.addEventListener("pointerdown", () => { if (ghostInput()) held.set(id, b.dataset.dir); });
    const up = () => held.delete(id);
    b.addEventListener("pointerup", up); b.addEventListener("pointercancel", up); b.addEventListener("pointerleave", up);
  });
  // drag on the pond moves the ghost relative to the finger
  let drag = null;
  stage.addEventListener("pointerdown", e => {
    if (!ghostInput() || e.target.closest(".card")) return;
    drag = { id: e.pointerId, x: e.clientX, y: e.clientY };
  });
  stage.addEventListener("pointermove", e => {
    if (!drag || drag.id !== e.pointerId || !G || !G.ghost || !G.snap) return;
    const cv = document.getElementById("cv");
    const r = cv ? cv.getBoundingClientRect() : null;
    if (!r || !r.width) return;
    const cell = r.width / G.snap.cols;
    G.my.x += (e.clientX - drag.x) / cell; G.my.y += (e.clientY - drag.y) / cell;
    drag.x = e.clientX; drag.y = e.clientY;
    clampGhost();
  });
  const endDrag = e => { if (drag && drag.id === e.pointerId) drag = null; };
  stage.addEventListener("pointerup", endDrag);
  stage.addEventListener("pointercancel", endDrag);

  function clampGhost() {
    const s = G.snap; if (!s) return;
    if (G.my.x < 0 || G.my.y < 0 || !isFinite(G.my.x) || !isFinite(G.my.y)) { G.my.x = (s.cols - 1) / 2; G.my.y = (s.rows - 1) / 2; }
    G.my.x = clamp(G.my.x, 0, s.cols - 1); G.my.y = clamp(G.my.y, 0, s.rows - 1);
  }
  function ghostList(includeMe) {
    const out = [], t = now();
    const act = activeGhosts();
    G.ghosts.forEach((g, id) => {
      const info = G.roster.get(id), p = G.prog[id];
      if (!info || info.gone || !p || active(p) || id === net.id || !act.includes(id)) return;
      const k = Math.min(1, (t - g.t) / 130);
      out.push({ id, name: info.name, x: g.px + (g.x - g.px) * k, y: g.py + (g.y - g.py) * k, me: false });
    });
    if (includeMe && G.my.x >= 0 && act.includes(net.id)) out.push({ id: net.id, name: "Du", x: G.my.x, y: G.my.y, me: true });
    return out;
  }

  // other frogs on the same shared pond (for followers/owners: my level; for ghosts: the leader's level)
  function peerList(level) {
    const out = [], t = now();
    G.frogs.forEach((f, id) => {
      const info = G.roster.get(id), p = G.prog[id];
      if (id === net.id || !info || info.gone || !p || !active(p) || !f.on || f.level !== level || t - f.t > FROG_STALE) return;
      out.push({ id, name: info.name, x: f.x, y: f.y, dir: f.dir, crown: id === G.leaderId, color: info.color, hat: (info.badge && info.badge.h) || "", pat: (info.badge && info.badge.p) || "" });
    });
    return out;
  }
  function frame() {
    const t = now(), dt = Math.min(0.1, (t - G.lastFrame) / 1000);
    G.lastFrame = t;
    const meW = G.prog[net.id], iWait = sync() && !G.ghost && waiting(meW);
    if (shared() && FJ.setPeers) {
      const me = G.prog[net.id];
      try { FJ.setPeers(G.ghost ? peerList(leaderLevel()) : iWait ? (G.wsnap ? peerList(me.level - 1) : []) : peerList(me ? me.level : 0)); } catch (e) {}
    }
    if (iWait) {
      // together mode, waiting: watch the pond the others are still on (with its ghosts, if the leader is there)
      if (G.wsnap && G.wsnap.level === meW.level - 1) {
        G.watching = true;
        try { FJ.showSpectator(G.wsnap, leaderLevel() === meW.level - 1 ? ghostList(false) : []); } catch (e) {}
      }
    } else if (G.watching) {
      G.watching = false; G.wsnap = null;
      try { FJ.hideSpectator(); } catch (e) {}
    }
    if (iWait) {
      // nothing else to drive while waiting
    } else if (G.ghost) {
      if (G.snap) {
        clampGhost();
        let vx = 0, vy = 0;
        held.forEach(d => { vx += DIRV[d][0]; vy += DIRV[d][1]; });
        if (vx || vy) {
          const l = Math.hypot(vx, vy);
          G.my.x += vx / l * GHOST_SPEED * dt; G.my.y += vy / l * GHOST_SPEED * dt;
          clampGhost();
        }
        try { FJ.showSpectator(G.snap, ghostList(true)); } catch (e) {}
        renderGhostButtons();
      }
    } else if (shared()) {
      // everyone on the leader's pond sees the ghosts
      const me = G.prog[net.id];
      try { FJ.setGhosts(me && me.level === leaderLevel() ? ghostList(false) : []); } catch (e) {}
    } else if (amLeader()) {
      try { FJ.setGhosts(ghostList(false)); } catch (e) {}
    }
  }

  // Share the room's message budget (Supabase free plan: 100 events/s, every delivery counts):
  // the one whose pond the ghosts watch gets most, active ghosts more than players who only report
  // their score. Recomputed once a second.
  function shareBudget(t) {
    if (!room || !room.setRate || t - (G.rateAt || 0) < 1000) return;
    G.rateAt = t;
    const ids = [], ghosts = activeGhosts(), sh = shared();
    G.roster.forEach((info, id) => { if (!info.gone) ids.push(id); });
    const weight = id => {
      const p = G.prog[id];
      if (!p) return 1;
      if (!active(p)) return ghosts.includes(id) ? 2 : 0.3;
      if (waiting(p)) return 0.3;
      if (sh) return p.own && (peerCount(id, p.level) || (p.level === leaderLevel() && ghosts.length) || waitersBehind(p.level)) ? 6 : 2;
      return id === G.leaderId && ghosts.length ? 6 : 1;
    };
    const sum = ids.reduce((a, id) => a + weight(id), 0) || 1;
    const rate = room.budget() * weight(net.id) / sum;
    G.rate = rate;
    room.setRate(rate);
  }
  // together mode: players waiting at the start of the next level (they watch this one)
  function waitersBehind(level) {
    if (!sync()) return 0;
    let n = 0;
    G.roster.forEach((info, id) => { const q = G.prog[id]; if (!info.gone && waiting(q) && q.level === level + 1) n++; });
    return n;
  }
  function peerCount(id, level) {
    let n = 0;
    G.roster.forEach((info, j) => { const q = G.prog[j]; if (j !== id && !info.gone && q && active(q) && q.level === level) n++; });
    return n;
  }
  function tick() {
    const t = now();
    shareBudget(t);
    if (shared()) {
      const me = G.prog[net.id];
      if (!G.ghost && me && active(me)) {
        // my frog for the others on my pond
        let f = null; try { f = FJ.frog(); } catch (e) {}
        if (f) {
          const key = [f.level, f.x, f.y, f.dir, f.on].join(",");
          if (key !== G.frogSent || t - G.frogAt > 1000) { G.frogSent = key; G.frogAt = t; send("frog", f); }
        }
        // I simulate my level: snapshots for the other frogs here, and for the ghosts if the leader is here
        if (FJ.role && FJ.role() === "owner") {
          const others = peerList(me.level).length > 0;
          const watched = (me.level === leaderLevel() && activeGhosts().length > 0) || waitersBehind(me.level) > 0;
          if (others || watched) { let s = null; try { s = FJ.snapshot(); } catch (e) {} if (s) send("snap", s); }
        }
      }
    } else if (amLeader() && ghostIds().length) {
      let s = null;
      try { s = FJ.snapshot(); } catch (e) { s = null; }
      if (s) send("snap", s);
    }
    // flying over a blue point eats it (no button): ask whoever simulates the leader's pond
    if (amActiveGhost() && G.my.x >= 0 && G.leaderId && G.snap && typeof G.snap.bonus === "string") {
      const cx = Math.round(G.my.x), cy = Math.round(G.my.y), sn = G.snap;
      if (cx >= 0 && cy >= 0 && cx < sn.cols && cy < sn.rows && sn.bonus[cy * sn.cols + cx] === "s") {
        const k = cx + "," + cy;
        if (!(t - (G.eatTry.get(k) || 0) < 1500)) { G.eatTry.set(k, t); send("act", { type: "eat", x: cx, y: cy }); }
      }
    }
    if (amActiveGhost() && G.my.x >= 0 && G.leaderId) {
      const m = G.my;
      const moved = Math.abs(m.x - m.sentX) > 0.01 || Math.abs(m.y - m.sentY) > 0.01;
      if (moved || t - m.sentAt > 1000) {
        m.sentX = m.x; m.sentY = m.y; m.sentAt = t;
        send("ghost", { x: Math.round(m.x * 100) / 100, y: Math.round(m.y * 100) / 100 });
      }
    }
    if (t - G.lastProg > 3000) sendProgress(true);    // heartbeat
    if (G.ghost) renderGhostButtons();
  }

  // small handle for debugging and tests
  window.FJMP = {
    ghostTo(x, y) { if (G) { G.my.x = +x; G.my.y = +y; } },   // tests: put the own ghost somewhere
    state: () => ({
      color: net ? net.color : -1,
      sent: room && room.sentCount ? room.sentCount() : 0,
      inRoom: !!room, host: isHost(), code: room && room.code, settings: Object.assign({}, settings),
      round: G ? { round: G.round, leader: G.leaderId, ghost: G.ghost, hasSnap: !!G.snap, rate: G.rate || 0,
        role: FJ.role ? FJ.role() : null, waiting: FJ.waiting ? FJ.waiting() : 0, watching: !!G.watching, activeGhosts: activeGhosts(), peers: shared() ? peerList((G.prog[net.id] || {}).level).length : 0, prog: JSON.parse(JSON.stringify(G.prog)), my: Object.assign({}, G.my), buzzLeft: Math.max(0, G.buzzEnd - now()) } : null,
      ranking: lastRanking,
    }),
  };
  // opened through an invitation link: go straight to the multiplayer screens
  if (pendingCode) setTimeout(safe(() => bMp.click()), 0);
})();
