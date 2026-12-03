#!/usr/bin/env python3
"""How much do buzzing ghosts hurt the leader? (needs Python Playwright)

The balance bot plays selected levels with one life while n ghosts buzz it. Ghost model:
when the shared cooldown is over, every ghost presses "Summen" after its own reaction time
(60 % attentive: 0.4-1.5 s, 40 % busy flying/eating: 2-8 s); the first press counts.
A buzz blocks hopping for its duration (queue cleared), like FJ.applyGhostAction.
Prints success rate, buzzes per minute and share of time frozen per cooldown rule.

    python3 tools/test/ghost_buzz.py [runs] [--smart]       # --smart: attentive ghosts buzz at dangerous moments
    python3 tools/test/ghost_buzz.py [runs] --range=1.5     # ghosts fly after the frog, buzz only within 1.5 cells
"""
import asyncio
import json
import os
import sys

from playwright.async_api import async_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNS = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 40
LEVELS = [4, 8, 12, 16, 20]
# cooldown rules: factor for n active ghosts
SMART = "--smart" in sys.argv
SPEED = next((float(a.split("=")[1]) for a in sys.argv if a.startswith("--speed=")), 4.5)
RANGE = next((float(a.split("=")[1]) for a in sys.argv if a.startswith("--range=")), 0.0)
RULES = {
    "konstant":          "n => 1",
    "+30%/Geist (jetzt)": "n => 1 + 0.3 * (n - 1)",
    "+10%/Geist":        "n => 1 + 0.1 * (n - 1)",
    "-5%/Geist":         "n => 1 - 0.05 * (n - 1)",
    "-8%/Geist":         "n => 1 - 0.08 * (n - 1)",
}
BUZZ = {"Sanft": (600, 8000), "Normal": (1000, 5000)}

JS = """([levels, runs, ghosts, ms, cdBase, factorSrc, smart, range, gspeed]) => {
  setMode('grow');
  const factor = eval(factorSrc);
  const near = (x, y, d) => pond.bees.some(b => b.alive && Math.abs(b.x - x) + Math.abs(b.y - y) <= d);
  function bot() {
    const opts = [['up', 0, -1], ['right', 1, 0], ['down', 0, 1], ['left', -1, 0]];
    const cur = pond.f[pond.fx][pond.fy];
    let best = null, bs = -1e9;
    for (const [d, dx, dy] of opts) {
      const x = pond.fx + dx, y = pond.fy + dy;
      if (!pond.ok(x, y)) continue;
      const c = pond.f[x][y];
      if (c.s >= 16 * DENS || near(x, y, 1)) continue;
      const sc = -(Math.abs(pond.ex - x) + Math.abs(pond.ey - y)) * 3 - c.s / DENS * 0.3 - (near(x, y, 2) ? 4 : 0);
      if (sc > bs) { bs = sc; best = d; }
    }
    const stay = cur.s < 15 * DENS && !near(pond.fx, pond.fy, 1);
    const here = -(Math.abs(pond.ex - pond.fx) + Math.abs(pond.ey - pond.fy)) * 3;
    return best && (bs > here - 1 || !stay) ? best : null;
  }
  // ticks until the first of n ghosts presses after the cooldown
  const reaction = () => Math.random() < 0.6 ? 24 + Math.random() * 66 : 120 + Math.random() * 360;
  const firstPress = n => { let m = Infinity; for (let i = 0; i < n; i++) m = Math.min(m, reaction()); return m; };
  // smart ghosts: an attentive one (60 %) waits for a dangerous moment and buzzes then (0.3 s reaction)
  const anyAttentive = n => { for (let i = 0; i < n; i++) if (Math.random() < 0.6) return true; return false; };
  const danger = () => near(pond.fx, pond.fy, 2) || pond.f[pond.fx][pond.fy].s > 13 * DENS;
  // flying ghosts (range > 0): each ghost steers towards where it last saw the frog (re-aims every
  // 0.25-0.6 s, aims a bit off), 35 % of the time it is busy elsewhere (eating, looking around);
  // it may only buzz within `range` cells and presses 0.2-0.5 s after it got there
  const SPEED = gspeed / 60;
  const mkGhost = () => ({ x: Math.random() * pond.cols, y: Math.random() * pond.rows, tx: 0, ty: 0, aimAt: 0, busyUntil: 0, inSince: -1 });
  function steer(g, t) {
    if (t >= g.aimAt) {
      g.aimAt = t + 15 + Math.random() * 21;
      if (t >= g.busyUntil && Math.random() < 0.08) g.busyUntil = t + 60 + Math.random() * 120;   // ~35 % of the time busy
      if (t < g.busyUntil) { g.tx = Math.random() * (pond.cols - 1); g.ty = Math.random() * (pond.rows - 1); }
      else { g.tx = pond.fx + (Math.random() - 0.5) * 1.2; g.ty = pond.fy + (Math.random() - 0.5) * 1.2; }
    }
    const dx = g.tx - g.x, dy = g.ty - g.y, d = Math.hypot(dx, dy);
    if (d > 0.05) { const k = Math.min(1, SPEED / d); g.x += dx * k; g.y += dy * k; }
  }
  const cdTicks = ghosts > 0 ? Math.round(cdBase * factor(ghosts) / 1000 * 60) : 0, buzzTicks = Math.round(ms / 1000 * 60);
  let ok = 0, ticks = 0, frozen = 0, buzzes = 0;
  for (const lv of levels) for (let r = 0; r < runs; r++) {
    game.newGame(); game.level = lv - 1; game.reserve = 0; game.startLevel(); game.state = 'play';
    let next = ghosts > 0 ? firstPress(ghosts) : Infinity, until = -1, ready = 0, sharp = smart && anyAttentive(ghosts), seen = -1;
    const gs = range > 0 ? Array.from({ length: ghosts }, mkGhost) : [];
    for (let t = 0; t < 7200; t++) {
      let press = range > 0 ? false : t >= next;
      if (range > 0) for (const g of gs) {
        steer(g, t);
        const inRange = Math.hypot(g.x - pond.fx, g.y - pond.fy) <= range;
        if (!inRange) { g.inSince = -1; continue; }
        if (g.inSince < 0) g.inSince = t + 12 + Math.random() * 18;
        if (t >= g.inSince && t >= ready) press = true;
      }
      if (!range && smart && ghosts > 0 && sharp && t >= ready) {
        if (danger()) { if (seen < 0) seen = t; if (t - seen >= 18) press = true; } else seen = -1;
      }
      if (press) {
        until = t + buzzTicks; buzzes++; ready = t + cdTicks; next = ready + firstPress(ghosts);
        sharp = smart && anyAttentive(ghosts); seen = -1;
      }
      const buzzed = t < until;
      if (buzzed) { game.queue = []; frozen++; }
      else if (game.state === 'play' && t % 8 === 0) { const d = bot(); if (d) game.queue.push(d); }
      game.tick(); ticks++;
      if (game.state === 'clear') { ok++; break; }
      if (game.state === 'dying') break;
    }
  }
  const n = levels.length * runs;
  return { success: ok / n, perMin: buzzes / (ticks / 3600), frozen: frozen / ticks, cd: cdTicks / 60 };
}"""


async def main():
    out = {}
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--disable-dev-shm-usage"])
        page = await b.new_page()
        await page.goto("file://" + os.path.join(ROOT, "index.html"))
        await page.wait_for_timeout(500)
        await page.evaluate("() => { Sound.on = false; }")   # thousands of runs: no audio nodes
        for bname, (ms, cd) in BUZZ.items():
            base = await page.evaluate(JS, [LEVELS, RUNS, 0, ms, cd, "n => 1", SMART, RANGE, SPEED])
            print(f"\n== Reichweite {RANGE or 'unbegrenzt'}, Geister {SPEED} Felder/s · {bname} ({ms} ms Summen, Grund-Abklingzeit {cd / 1000:.0f} s) – ohne Geister: {base['success']:.0%} geschafft")
            print(f"{'Regel':22} " + " ".join(f"{n} Geist{'er' if n > 1 else '  '}".rjust(17) for n in range(1, 6)))
            for rname, src in RULES.items():
                cells = []
                for n in range(1, 6):
                    r = await page.evaluate(JS, [LEVELS, RUNS, n, ms, cd, src, SMART, RANGE, SPEED])
                    out[(bname, rname, n)] = r
                    cells.append(f"{r['perMin']:4.1f}/min {r['frozen']:3.0%} {r['cd']:4.1f}s".rjust(17))
                print(f"{rname:22} " + " ".join(cells))
            out[(bname, "baseline")] = base
        await b.close()
    json.dump({"|".join(map(str, k)): v for k, v in out.items()}, open("/tmp/ghost_buzz.json", "w"))


asyncio.run(main())
