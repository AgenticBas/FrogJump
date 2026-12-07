#!/usr/bin/env python3
"""Smoke test for Frog Jump (needs Python Playwright with Chromium).

Serves the repository root on localhost, opens the game on a phone and a desktop
viewport and checks: no JavaScript errors, menu works, both modes start, every
level of both modes simulates for a while without exceptions, service worker
registers. Screenshots go to /tmp/frogjump-*.png.

    python3 tools/test/smoke.py
"""
import asyncio
import functools
import http.server
import os
import socketserver
import sys
import threading

from playwright.async_api import async_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    handler = functools.partial(Quiet, directory=ROOT)
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}/"


SIMULATE_ALL_LEVELS = """(mode) => {
  setMode(mode);
  const result = [];
  for (let lv = 0; lv < NUM_LEVELS; lv++) {
    game.newGame(); game.level = lv; game.reserve = 8; game.startLevel();
    for (let t = 0; t < 3000; t++) {
      if (game.state === 'play' && Math.random() < 0.05)
        game.queue.push(['up', 'right', 'down', 'left'][Math.floor(Math.random() * 4)]);
      game.tick();
      if (t % 300 === 0) render();
      if (game.state === 'over' || game.state === 'win') break;
    }
    result.push([lv + 1, pond.cols + 'x' + pond.rows]);
  }
  return result;
}"""


async def main():
    httpd, url = serve()
    errors = []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for name, kw in [("phone", dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)),
                         ("desktop", dict(viewport={"width": 1200, "height": 800}))]:
            page = await browser.new_page(**kw)
            # no network in tests: answer the online leaderboard (desktop side panel) with an empty list
            await page.route("**/rest/v1/rpc/**", lambda r: r.fulfill(status=200, content_type="application/json",
                                                                     body='{"rows":[],"mine":null}',
                                                                     headers={"Access-Control-Allow-Origin": "*"}))
            page.on("pageerror", lambda e, n=name: errors.append(f"{n}: {e}"))
            page.on("console", lambda m, n=name: errors.append(f"{n} console: {m.text}") if m.type == "error" else None)
            await page.goto(url)
            await page.wait_for_timeout(1200)
            await page.screenshot(path=f"/tmp/frogjump-{name}-menu.png")
            for mode in ("grow", "fixed"):
                await page.click("#bSolo")   # start page -> single player (mode cards)
                await page.click(f"[data-mode={mode}]")
                await page.click("#bPlay")
                await page.wait_for_timeout(1500)
                await page.screenshot(path=f"/tmp/frogjump-{name}-{mode}.png")
                await page.evaluate("game.state='menu'; showOverlay('ovMenu')")
            if name == "phone":
                print("service worker:", await page.evaluate("navigator.serviceWorker.getRegistration().then(r => !!r)"))
                for mode in ("grow", "fixed"):
                    sizes = await page.evaluate(SIMULATE_ALL_LEVELS, mode)
                    print(mode, "levels simulated:", len(sizes), "sizes:", sorted({s for _, s in sizes}))
        await browser.close()
    httpd.shutdown()
    print("errors:", errors or "none")
    sys.exit(1 if errors else 0)


asyncio.run(main())
