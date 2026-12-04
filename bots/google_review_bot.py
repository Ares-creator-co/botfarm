from __future__ import annotations

import asyncio
from typing import Any

from bots.base import BaseBot, NeedsLogin
from playwright.async_api import Page


class GoogleReviewBot(BaseBot):
    MAPS_URL = "https://www.google.com/maps"

    async def check_login(self, page: Page) -> dict[str, Any]:
        await page.goto("https://www.google.com", wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(2.0)
        el = await page.query_selector("a[href*='accounts.google.com/SignOutOptions'], "
                                       "img[alt*='Google Account'], [aria-label*='Google Account']")
        signed_in = el is not None
        label = ""
        if el:
            label = ((await el.get_attribute("aria-label")) or "")[:80]
        return {"signed_in": signed_in, "label": label}

    async def login(self, page: Page, username: str | None = None,
                    password: str | None = None) -> dict[str, Any]:
        status = await self.check_login(page)
        if status["signed_in"]:
            return status
        if not (username or self.username):
            raise NeedsLogin("google session not signed in")
        username = username or self.username
        await page.goto("https://accounts.google.com/ServiceLogin", wait_until="domcontentloaded",
                        timeout=60000)
        await self.human_pause_long()
        await self.human_type(page, "input[type='email']", username or "")
        await self.human_pause()
        await self.human_click(page, "#identifierNext button")
        await asyncio.sleep(3.0)
        if password:
            await self.human_type(page, "input[type='password']", password)
            await self.human_pause()
            await self.human_click(page, "#passwordNext button")
            await asyncio.sleep(4.0)
        return await self.check_login(page)

    async def write_review(self, page: Page, place_query: str, rating: int, text: str) -> dict[str, Any]:
        # TODO: selector hardening — Google Maps DOM changes frequently and uses
        # obfuscated class names; aria-labels are more stable than classes.
        steps: list[dict[str, Any]] = []

        def step(name: str, ok: bool, detail: str = "") -> None:
            steps.append({"step": name, "ok": ok, "detail": detail})

        status = await self.check_login(page)
        step("login_check", status["signed_in"], status["label"])
        if not status["signed_in"]:
            raise NeedsLogin("google session not signed in for review")

        await page.goto(self.MAPS_URL, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        search = await page.query_selector("input#searchboxinput")
        if not search:
            step("maps_search_box", False, "search box not found")
            return {"status": "failed", "steps": steps}
        await self.type_into(page, search, place_query)
        await self.human_pause()
        await page.keyboard.press("Enter")
        await page.wait_for_load_state("domcontentloaded", timeout=60000)
        await asyncio.sleep(5.0)
        step("search", True, place_query)

        clicked = False
        for sel in ["button[aria-label*='Reviews']", "button[aria-label*='reviews']",
                    "button[jsaction*='review']"]:
            try:
                el = await page.query_selector(sel)
                if el:
                    await el.click()
                    clicked = True
                    break
            except Exception:
                continue
        if not clicked:
            step("open_reviews_tab", False, "reviews tab not found")
            return {"status": "failed", "steps": steps}
        await asyncio.sleep(3.0)
        step("open_reviews_tab", True)

        write_btn = None
        for sel in ["button[aria-label*='Write a review']", "button:has-text('Write a review')"]:
            write_btn = await page.query_selector(sel)
            if write_btn:
                break
        if not write_btn:
            step("open_write_review", False, "write review button not found")
            return {"status": "failed", "steps": steps}
        await write_btn.click()
        await asyncio.sleep(4.0)
        step("open_write_review", True)

        try:
            stars = await page.query_selector_all("span[role='img'][aria-label*='star'], "
                                                  "button[jsaction*='rating']")
            if not stars:
                raise RuntimeError("star widgets not found")
            idx = min(max(rating, 1), 5) - 1
            if idx < len(stars):
                await stars[idx].click()
                await self.human_pause()
            step("star_rating", True, str(rating))
        except Exception as exc:
            step("star_rating", False, str(exc))
            return {"status": "failed", "steps": steps}

        try:
            box = await page.query_selector("textarea[aria-label*='review'], "
                                            "div[role='textbox'][contenteditable='true']")
            if not box:
                raise RuntimeError("review text box not found")
            await box.click()
            await page.keyboard.type(text, delay=self.rng.randint(60, 180))
            step("fill_text", True)
        except Exception as exc:
            step("fill_text", False, str(exc))
            return {"status": "failed", "steps": steps}

        try:
            submit = await page.query_selector("button:has-text('Post'), "
                                               "button[aria-label*='Post']")
            if not submit:
                raise RuntimeError("post button not found")
            await submit.click()
            await asyncio.sleep(4.0)
            step("submit", True)
        except Exception as exc:
            step("submit", False, str(exc))
            return {"status": "failed", "steps": steps}

        return {"status": "submitted", "steps": steps}
