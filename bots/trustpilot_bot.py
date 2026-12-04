from __future__ import annotations

import asyncio
from typing import Any

from bots.base import BaseBot, NeedsLogin
from playwright.async_api import Page


class TrustpilotBot(BaseBot):
    BASE = "https://www.trustpilot.com"

    async def check_login_status(self, page: Page) -> dict[str, Any]:
        await page.goto(self.BASE, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(3.0)
        logged_in = False
        label = ""
        for sel in ["[data-logindata-account]", "header button[aria-label*='account']",
                    "[data-consumer-info]", "a[href*='/user/']"]:
            el = await page.query_selector(sel)
            if el:
                label = ((await el.get_attribute("aria-label")) or "")[:80] or \
                    ((await el.text_content()) or "")[:80]
                logged_in = bool(label.strip())
                break
        return {"url": page.url, "logged_in": logged_in, "label": label.strip()}

    async def login(self, page: Page, username: str | None = None,
                    password: str | None = None) -> dict[str, Any]:
        username = username or self.username
        password = password or self.password
        if not (username and password):
            raise NeedsLogin("trustpilot not logged in and no credentials provided")
        await page.goto(f"{self.BASE}/login", wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        email_el = await page.query_selector("input[name='email'], input[type='email']")
        if not email_el:
            raise RuntimeError("trustpilot login email field not found")
        await self.type_into(page, email_el, username)
        await self.human_pause()
        btn = await page.query_selector("button[type='submit'], a.continue-btn")
        if btn:
            await btn.click()
            await asyncio.sleep(2.0)
        pass_el = await page.query_selector("input[name='password'], input[type='password']")
        if not pass_el:
            raise RuntimeError("trustpilot login password field not found")
        await self.type_into(page, pass_el, password)
        await self.human_pause()
        submit = await page.query_selector("button[type='submit']")
        if not submit:
            raise RuntimeError("trustpilot login submit not found")
        await submit.click()
        await page.wait_for_load_state("domcontentloaded", timeout=60000)
        await asyncio.sleep(3.0)
        status = await self.check_login_status(page)
        return status

    async def write_review(self, page: Page, domain: str, rating: int,
                           title: str, text: str) -> dict[str, Any]:
        steps: list[dict[str, Any]] = []

        def step(name: str, ok: bool, detail: str = "") -> None:
            steps.append({"step": name, "ok": ok, "detail": detail})

        status = await self.check_login_status(page)
        step("login_check", status["logged_in"], status["label"])
        if not status["logged_in"] and not self.username:
            raise NeedsLogin("trustpilot session not logged in")

        await page.goto(f"{self.BASE}/review/{domain}", wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        step("goto_domain", True, page.url)

        write_btn = None
        for sel in ["a[href*='review/'][data-button-action]", "button:has-text('Write a review')",
                    "a:has-text('Write a review')"]:
            write_btn = await page.query_selector(sel)
            if write_btn:
                break
        if not write_btn:
            step("open_write_review", False, "button not found")
            return {"status": "failed", "steps": steps}
        await write_btn.click()
        await page.wait_for_load_state("domcontentloaded", timeout=60000)
        await asyncio.sleep(3.0)
        step("open_write_review", True, page.url)

        star_sel = f"input[name='stars'][value='{rating}'], label[for='stars-{rating}'], " \
                   f"[data-rating='{rating}']"
        try:
            star = await page.query_selector(star_sel)
            if not star:
                raise RuntimeError("star input not found")
            await star.click()
            await self.human_pause()
            step("star_rating", True, str(rating))
        except Exception as exc:
            step("star_rating", False, str(exc))
            return {"status": "failed", "steps": steps}

        try:
            title_el = await page.query_selector(
                "input[name='title'], textarea[name='title'], form input[id*='title']")
            review_el = await page.query_selector(
                "textarea[name='review'], form textarea[id*='review']")
            if title_el:
                await self.type_into(page, title_el, title)
                await self.human_pause()
            if not review_el:
                raise RuntimeError("review textarea not found")
            await self.type_into(page, review_el, text)
            step("fill_fields", True, title)
        except Exception as exc:
            step("fill_fields", False, str(exc))
            return {"status": "failed", "steps": steps}

        if rating < 5:
            await self.human_pause_long()
        try:
            submit = await page.query_selector(
                "form button[type='submit'], button:has-text('Submit review'), "
                "a[data-button-action='submit-review']")
            if not submit:
                raise RuntimeError("submit button not found")
            await submit.click()
            await page.wait_for_load_state("domcontentloaded", timeout=60000)
            await asyncio.sleep(3.0)
            step("submit", True, page.url)
        except Exception as exc:
            step("submit", False, str(exc))
            return {"status": "failed", "steps": steps}

        return {"status": "submitted", "steps": steps}
