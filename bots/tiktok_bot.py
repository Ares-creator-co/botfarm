from __future__ import annotations

import asyncio
from typing import Any

from bots.base import BaseBot, NeedsLogin
from playwright.async_api import Page


class TikTokBot(BaseBot):
    BASE = "https://www.tiktok.com"
    LOGIN_URL = "https://www.tiktok.com/login"

    async def check_login(self, page: Page) -> dict[str, Any]:
        await page.goto(self.BASE, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(4.0)
        logged_in = await self._detect_logged_in(page)
        if not logged_in:
            raise NeedsLogin(f"tiktok not logged in (url={page.url[:100]})")
        return {"url": page.url, "logged_in": True}

    async def _detect_logged_in(self, page: Page) -> bool:
        for sel in ("img[data-e2e='profile-icon']",
                    "[data-e2e='profile-icon']",
                    "button[aria-label*='profile']",
                    "[data-e2e='nav-profile']",
                    "div[data-e2e='top-bar'] img[alt*='avatar']"):
            if await page.query_selector(sel):
                return True
        return False

    async def ensure_logged_in(self, page: Page) -> None:
        await page.goto(self.BASE, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(2.0)
        if await self._detect_logged_in(page):
            return
        if not (self.username and self.password):
            raise NeedsLogin("tiktok session not logged in and no credentials provided")
        await self.login(page, self.username, self.password)

    async def login(self, page: Page, username: str, password: str) -> None:
        await page.goto(self.LOGIN_URL, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        # login page offers phone/QR/username+social options; use the username tab
        tab = await page.query_selector(
            "[data-e2e='login-username'], "
            "div:has-text('Use phone / email / username'), "
            "a:has-text('Log in with username')")
        if tab:
            try:
                await tab.click(timeout=8000)
                await asyncio.sleep(2.0)
            except Exception:
                pass
        user_el = await page.query_selector(
            "input[name='username'], input[placeholder*='username' i], input[type='text']")
        pw_el = await page.query_selector("input[type='password']")
        if not (user_el and pw_el):
            # QR/phone-first layout or unexpected page
            raise NeedsLogin(f"tiktok login: no username/password fields (url={page.url[:100]})")
        await self.type_into(page, user_el, username)
        await self.human_pause()
        await self.type_into(page, pw_el, password)
        await self.human_pause()
        for _ in range(5):
            try:
                await page.wait_for_selector("div[data-e2e='challenge-container'] iframe, "
                                             "div.captcha-verify-container", timeout=2000)
                await asyncio.sleep(4.0)
            except Exception:
                break
        btn = await page.query_selector(
            "button[data-e2e='login-button'], button[type='submit']:has-text('Log in')")
        if not btn:
            raise NeedsLogin("tiktok login: submit button not found")
        await btn.click()
        await page.wait_for_load_state("domcontentloaded", timeout=60000)
        await asyncio.sleep(4.0)
        if not await self._detect_logged_in(page):
            raise NeedsLogin(f"tiktok login failed for {username} (captcha/2FA possible)")

    async def watch_feed(self, page: Page, n: int = 5) -> dict[str, Any]:
        """Watch n videos on the For You feed with humanized dwell times."""
        await self.ensure_logged_in(page)
        await page.goto(f"{self.BASE}/foryou", wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        watched = 0
        for _ in range(n):
            await asyncio.sleep(self.rng.uniform(3.0, 12.0))
            if self.rng.random() < 0.3:
                await self.random_scroll(page, times=1)
            await page.mouse.wheel(0, self.rng.randint(700, 1100))
            await asyncio.sleep(self.rng.uniform(1.0, 2.5))
            watched += 1
        return {"status": "watched", "count": watched}

    async def like_video(self, page: Page, video_url: str) -> dict[str, Any]:
        await self.ensure_logged_in(page)
        await page.goto(video_url, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        btn = await page.query_selector(
            "[data-e2e='like-button'], button[aria-label*='like' i]")
        if not btn:
            return {"status": "like-button-not-found", "url": video_url}
        await btn.click(timeout=8000)
        await asyncio.sleep(2.0)
        return {"status": "liked", "url": video_url}

    async def follow(self, page: Page, user: str) -> dict[str, Any]:
        await self.ensure_logged_in(page)
        handle = user.strip().lstrip("@")
        url = f"{self.BASE}/@{handle}"
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        btn = await page.query_selector(
            "[data-e2e='follow-button'], button:has-text('Follow'):not(:has-text('Following'))")
        if not btn:
            return {"status": "already-following-or-not-found", "url": url}
        await btn.click(timeout=8000)
        await asyncio.sleep(2.0)
        return {"status": "followed", "url": url}

    async def post_comment(self, page: Page, video_url: str, text: str) -> dict[str, Any]:
        await self.ensure_logged_in(page)
        await page.goto(video_url, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        box = await page.query_selector(
            "div[data-e2e='comment-input'], "
            "div[contenteditable='true'][data-e2e*='comment'], "
            "div[contenteditable='true']")
        if not box:
            raise RuntimeError(f"tiktok comment box not found on {video_url}")
        await self.type_into(page, box, text)
        await self.human_pause()
        sent = False
        submit = await page.query_selector("[data-e2e='comment-send'], button:has-text('Post')")
        if submit:
            await submit.click(timeout=8000)
            sent = True
        else:
            await page.keyboard.press("Enter")
            sent = True
        await asyncio.sleep(2.5)
        return {"status": "submitted" if sent else "failed", "url": video_url}
