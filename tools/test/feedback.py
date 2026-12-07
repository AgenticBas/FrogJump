#!/usr/bin/env python3
"""Feedback form test (needs Python Playwright with Chromium).

Real mp/leaderboard.js, Supabase answered by request interception: button only with a
configured project, validation, payload (kind, message, version, platform, coarse client),
server error shown, success clears the form, no JS errors.

    python3 tools/test/feedback.py
"""
import asyncio
import json
import os
import sys

from playwright.async_api import async_playwright

sys.path.insert(0, os.path.dirname(__file__))
from board import serve  # noqa: E402  (board.py only runs its test under __main__)


async def main():
    httpd, url = serve()
    calls, state = [], {"answer": {"ok": True}}

    async def fake(route, request):
        calls.append(json.loads(request.post_data or "{}"))
        await route.fulfill(status=200, content_type="application/json", body=json.dumps(state["answer"]),
                            headers={"Access-Control-Allow-Origin": "*"})

    errors = []
    async with async_playwright() as p:
        b = await p.chromium.launch()
        page = await b.new_page(viewport={"width": 390, "height": 844})
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.route("**/rest/v1/rpc/fj_submit_feedback", fake)
        await page.goto(url + "index.html")
        await page.wait_for_load_state("load")
        await page.click("#bSettings")
        assert await page.is_visible("#bFeedback"), "feedback button missing"
        await page.click("#bFeedback")
        assert await page.is_visible("#ovFeedback")
        await page.click("#bFbSend")
        assert "mehr" in await page.text_content("#fbErr")
        assert not calls

        await page.click("#fbKinds button[data-k=idea]")
        await page.fill("#fbText", "Ein Partymodus wäre toll!")
        state["answer"] = {"ok": False, "error": "rate"}
        await page.click("#bFbSend")
        await page.wait_for_timeout(300)
        assert "warte" in await page.text_content("#fbErr")
        assert await page.input_value("#fbText") == "Ein Partymodus wäre toll!", "text must stay after an error"

        state["answer"] = {"ok": True}
        await page.click("#bFbSend")
        await page.wait_for_timeout(300)
        assert "Danke" in await page.text_content("#fbOk")
        assert await page.input_value("#fbText") == ""
        last = calls[-1]
        assert last["p_kind"] == "idea" and last["p_message"] == "Ein Partymodus wäre toll!", last
        assert last["p_platform"] == "web" and last["p_version"] and " · " in last["p_client"], last
        assert len(last["p_device"]) == 36
        await page.screenshot(path="/tmp/frogjump-feedback.png")

        page2 = await b.new_page()
        await page2.route("**/mp/config.js", lambda r: r.fulfill(status=200, content_type="text/javascript", body="window.FJ_CONFIG={};"))
        await page2.goto(url + "index.html")
        await page2.wait_for_load_state("load")
        await page2.click("#bSettings")
        assert not await page2.is_visible("#bFeedback"), "button must hide without Supabase"
        await b.close()
    httpd.shutdown()
    print("errors:", errors or "none")
    print("feedback test passed" if not errors else "feedback test FAILED")
    sys.exit(1 if errors else 0)


asyncio.run(main())
