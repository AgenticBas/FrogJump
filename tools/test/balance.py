#!/usr/bin/env python3
"""Difficulty check for Frog Jump with a simple bot (needs Python Playwright).

Plays every level N times with a single life and prints per level: success rate,
deaths by bee / water / other, average seconds to clear, average and max share of
the pond covered by lilies. The bot only looks 1-2 fields ahead, so absolute
numbers are pessimistic; use it to compare versions and to see how the curve rises.

    python3 tools/test/balance.py fixed 40     # mode: grow | fixed, runs per level
"""
import asyncio
import os
import sys

from playwright.async_api import async_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

JS = """([mode, runs]) => {
  setMode(mode);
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
  const out = [];
  for (let lv = 0; lv < NUM_LEVELS; lv++) {
    let ok = 0, bee = 0, water = 0, other = 0, tsum = 0, cov = 0, cn = 0, mx = 0;
    for (let r = 0; r < runs; r++) {
      game.newGame(); game.level = lv; game.reserve = 0; game.startLevel(); game.state = 'play';
      let t = 0;
      for (; t < 7200; t++) {
        if (game.state === 'play' && t % 8 === 0) { const d = bot(); if (d) game.queue.push(d); }
        if (t % 30 === 0) {
          let a = 0, n = 0;
          for (const col of pond.f) for (const c of col) { n++; if (c.s < DEAD) a++; }
          cov += a / n; cn++; mx = Math.max(mx, a / n);
        }
        game.tick();
        if (game.state === 'clear') { ok++; tsum += t; break; }
        if (game.state === 'dying') {
          if (game.deathKind === 'bee') bee++; else if (game.deathKind === 'water') water++; else other++;
          break;
        }
      }
      if (t >= 7200) other++;
    }
    out.push({ level: lv + 1, success: Math.round(ok / runs * 100) + '%', bee, water, other,
               seconds: ok ? +(tsum / ok / 60).toFixed(1) : null,
               cover: Math.round(cov / cn * 100) + '%', maxCover: Math.round(mx * 100) + '%' });
  }
  return out;
}"""


async def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "grow"
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.goto("file://" + os.path.join(ROOT, "index.html"))
        await page.wait_for_timeout(300)
        for row in await page.evaluate(JS, [mode, runs]):
            print(row)
        await browser.close()


asyncio.run(main())
