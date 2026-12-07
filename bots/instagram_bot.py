from __future__ import annotations

import asyncio
from typing import Any

from bots.base import BaseBot, NeedsLogin
from playwright.async_api import Page


class NeedsVerification(Exception):
    def __init__(self, message: str, url: str = "") -> None:
        super().__init__(f"{message} (url={url})")
        self.url = url


class InstagramBot(BaseBot):
    BASE = "https://www.instagram.com"
    LOGIN_URL = "https://www.instagram.com/accounts/login/"

    async def _dismiss_popups(self, page: Page) -> None:
        """Handle 'Save your login info' + notification permission popups."""
        for _ in range(4):
            clicked = False
            for sel in ("button:has-text('Not now')", "button:has-text('Not Now')",
                        "div[role='button']:has-text('Not now')"):
                el = await page.query_selector(sel)
                if el:
                    try:
                        await el.click(timeout=5000)
                        clicked = True
                        await asyncio.sleep(1.5)
                        break
                    except Exception:
                        continue
            if not clicked:
                break

    async def _checkpoint(self, page: Page) -> bool:
        url = page.url
        if "/challenge" in url or "checkpoint" in url:
            return True
        try:
            content = (await page.content())[:4000].lower()
        except Exception:
            return False
        return "checkpoint" in content or "we detected an unusual login" in content \
            or "help us confirm" in content

    async def login(self, page: Page, username: str, password: str) -> None:
        await page.goto(self.LOGIN_URL, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        user_el = await page.query_selector("input[name='username'], input[aria-label*='Phone']")
        pw_el = await page.query_selector("input[name='password'], input[type='password']")
        if not (user_el and pw_el):
            raise NeedsLogin(f"instagram login page unexpected (url={page.url[:100]})")
        await self.type_into(page, user_el, username)
        await self.human_pause()
        await self.type_into(page, pw_el, password)
        await self.human_pause()
        btn = await page.query_selector("button[type='submit'], div[role='button']:has-text('Log in')")
        if not btn:
            raise NeedsLogin("instagram login: submit button not found")
        await btn.click()
        await page.wait_for_load_state("domcontentloaded", timeout=60000)
        await asyncio.sleep(4.0)
        if await self._checkpoint(page):
            raise NeedsVerification("instagram checkpoint/verification challenge", page.url)
        await self._dismiss_popups(page)
        if not await self.is_logged_in(page):
            raise NeedsLogin(f"instagram login failed for {username}")

    async def is_logged_in(self, page: Page) -> bool:
        await page.goto(self.BASE, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(3.0)
        return await self._detect_logged_in(page)

    async def _detect_logged_in(self, page: Page) -> bool:
        for sel in ("svg[aria-label='Home']", "svg[aria-label*='Home']",
                    "a[href='/explore/'] + a[href='/']", "nav a[href='/']",
                    "svg[aria-label*='Notifications']",
                    "img[alt*='profile picture']"):
            if await page.query_selector(sel):
                return True
        return False

    async def check_login(self, page: Page) -> dict[str, Any]:
        await page.goto(self.BASE, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(3.0)
        if await self._checkpoint(page):
            raise NeedsVerification("instagram checkpoint detected", page.url)
        logged_in = await self._detect_logged_in(page)
        if not logged_in:
            raise NeedsLogin(f"instagram not logged in (url={page.url[:100]})")
        return {"url": page.url, "logged_in": True}

    async def ensure_logged_in(self, page: Page) -> None:
        await page.goto(self.BASE, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(2.0)
        if await self._checkpoint(page):
            raise NeedsVerification("instagram checkpoint detected", page.url)
        if await self._detect_logged_in(page):
            return
        if not (self.username and self.password):
            raise NeedsLogin("instagram session not logged in and no credentials provided")
        await self.login(page, self.username, self.password)

    async def post_comment(self, page: Page, post_url: str, text: str) -> dict[str, Any]:
        await self.ensure_logged_in(page)
        await page.goto(post_url, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        box = await page.query_selector(
            "textarea[placeholder*='Add a comment'], form textarea, div[role='textbox']")
        if not box:
            raise RuntimeError(f"instagram comment box not found on {post_url}")
        await self.type_into(page, box, text)
        await self.human_pause()
        post_btn = await page.query_selector(
            "button[type='submit']:not([disabled]), div[role='button']:has-text('Post')")
        if not post_btn:
            raise RuntimeError("instagram comment submit button not found")
        await post_btn.click()
        await asyncio.sleep(3.0)
        return {"status": "submitted", "url": post_url}

    async def follow(self, page: Page, username: str) -> dict[str, Any]:
        await self.ensure_logged_in(page)
        url = f"{self.BASE}/{username.strip().lstrip('@')}/"
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        btn = await page.query_selector(
            "header button:has-text('Follow'):not(:has-text('Following'))",
            )
        if not btn:
            for el in await page.query_selector_all("header button"):
                label = ((await el.text_content()) or "").strip()
                if label in ("Follow", "Follow Back"):
                    btn = el
                    break
        if not btn:
            return {"status": "already-following-or-blocked", "url": url}
        await btn.click()
        await asyncio.sleep(2.0)
        return {"status": "followed", "url": url}

    async def like_post(self, page: Page, post_url: str) -> dict[str, Any]:
        await self.ensure_logged_in(page)
        await page.goto(post_url, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        btn = await page.query_selector(
            "section span svg[aria-label='Like'], "
            "svg[aria-label='Like'], "
            "button[aria-label='Like'], "
            "article svg[aria-label*='Like']")
        if not btn:
            return {"status": "already-liked-or-not-found", "url": post_url}
        try:
            await btn.click(timeout=8000)
        except Exception:
            await self.human_click(page, "svg[aria-label='Like']")
        await asyncio.sleep(2.0)
        return {"status": "liked", "url": post_url}

    async def story_view(self, page: Page, username: str) -> dict[str, Any]:
        await self.ensure_logged_in(page)
        url = f"{self.BASE}/{username.strip().lstrip('@')}/"
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        ring = await page.query_selector(
            "header canvas, header button[aria-label*='story'], header img[alt*='story']")
        detail = "story-ring-found" if ring else "no-story-ring"
        if ring:
            try:
                await ring.click(timeout=5000)
                await asyncio.sleep(self.rng.uniform(3.0, 8.0))
                await page.keyboard.press("Escape")
                detail = "story-viewed"
            except Exception:
                detail = "story-click-failed"
        return {"status": "stub", "detail": detail, "url": url}
