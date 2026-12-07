from __future__ import annotations

import asyncio
import re
from typing import Any

from bots.base import BaseBot, NeedsLogin
from playwright.async_api import Page


class YouTubeBot(BaseBot):
    BASE = "https://www.youtube.com"

    async def check_login(self, page: Page) -> dict[str, Any]:
        await page.goto(self.BASE, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(4.0)
        logged_in, email = await self._detect_logged_in(page)
        if not logged_in:
            raise NeedsLogin(f"youtube not logged in (url={page.url[:100]})")
        return {"url": page.url, "logged_in": True, "email": email}

    async def _detect_logged_in(self, page: Page) -> tuple[bool, str]:
        avatar = await page.query_selector(
            "button#avatar-btn, img#avatar-btn, ytd-topbar-menu-button-renderer, "
            "img[alt*='Avatar'], button[aria-label*='account' i]")
        email = ""
        if avatar:
            label = (await avatar.get_attribute("aria-label")) or ""
            title = (await avatar.get_attribute("title")) or ""
            for text in (label, title):
                m = re.search(r"[\w.+-]+@[\w.-]+", text)
                if m:
                    email = m.group()
                    break
        return (avatar is not None, email)

    async def ensure_logged_in(self, page: Page) -> None:
        await page.goto(self.BASE, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(3.0)
        logged_in, _ = await self._detect_logged_in(page)
        if not logged_in:
            raise NeedsLogin("youtube session not logged in (no Google SSO session)")

    async def check_youtube_via_google(self, page: Page) -> dict[str, Any]:
        """Gmail accounts are Google SSO: if the Gmail session in the Octo profile
        is logged in, youtube.com is typically signed in too. Navigate to
        youtube.com and detect the signed-in state, returning the email."""
        await page.goto(self.BASE, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(4.0)
        logged_in, email = await self._detect_logged_in(page)
        if not logged_in:
            # fall back to Google's account chooser, which lists active sessions
            await page.goto("https://accounts.google.com/SignOutOptions?continue="
                            "https%3A%2F%2Fwww.youtube.com",
                            wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(3.0)
            body = await page.inner_text("body")
            m = re.search(r"[\w.+-]+@[\w.-]+", body)
            if m and "Choose an account" not in body:
                logged_in = True
                email = m.group()
        return {"url": self.BASE, "logged_in": logged_in, "email": email}

    async def watch_video(self, page: Page, url: str, seconds: int = 60) -> dict[str, Any]:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        # play/pause like a fidgety human
        try:
            await page.query_selector("video").click(timeout=5000)
            await asyncio.sleep(1.0)
        except Exception:
            pass
        elapsed = 0.0
        while elapsed < seconds:
            chunk = self.rng.uniform(4.0, 12.0)
            await asyncio.sleep(chunk)
            elapsed += chunk
            roll = self.rng.random()
            if roll < 0.15:
                # pause briefly then resume
                try:
                    await page.keyboard.press("k")
                    await asyncio.sleep(self.rng.uniform(1.0, 4.0))
                    await page.keyboard.press("k")
                except Exception:
                    pass
            elif roll < 0.3:
                await self.random_scroll(page, times=1)
            elif roll < 0.38:
                # fiddle with quality via player settings (best-effort)
                try:
                    await page.query_selector(".ytp-settings-button").click(timeout=4000)
                    await asyncio.sleep(1.0)
                    await page.query_selector(".ytp-panelmenu .ytp-menuitem:last-child").click(timeout=4000)
                    await asyncio.sleep(1.0)
                    items = await page.query_selector_all(".ytp-quality-menu .ytp-menuitem")
                    if items:
                        await self.rng.choice(items).click(timeout=4000)
                except Exception:
                    pass
            elif roll < 0.45 and elapsed > seconds * 0.4:
                # scroll into the comments and skim
                try:
                    await page.evaluate(
                        "document.getElementById('comments')?.scrollIntoView({behavior:'smooth'})")
                    await asyncio.sleep(self.rng.uniform(3.0, 8.0))
                    await self.random_scroll(page, times=1)
                    await page.evaluate("window.scrollTo(0,0)")
                except Exception:
                    pass
        return {"status": "watched", "seconds": round(elapsed, 1), "url": url}

    async def like_video(self, page: Page, url: str) -> dict[str, Any]:
        await self.ensure_logged_in(page)
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        btn = await page.query_selector(
            "button[aria-label*='like' i]:not([aria-label*='dislike' i]), "
            "#like-button button, ytd-toggle-button-renderer button")
        if not btn:
            return {"status": "like-button-not-found", "url": url}
        await btn.click(timeout=8000)
        await asyncio.sleep(2.0)
        return {"status": "liked", "url": url}

    async def subscribe(self, page: Page, channel_url: str) -> dict[str, Any]:
        await self.ensure_logged_in(page)
        await page.goto(channel_url, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        btn = await page.query_selector(
            "yt-subscribe-button button, "
            "button[aria-label*='Subscribe'], "
            "#subscribe-button button")
        if not btn:
            return {"status": "subscribe-button-not-found", "url": channel_url}
        label = ((await btn.text_content()) or "").strip().lower()
        if "subscribed" in label:
            return {"status": "already-subscribed", "url": channel_url}
        await btn.click(timeout=8000)
        await asyncio.sleep(2.0)
        return {"status": "subscribed", "url": channel_url}

    async def comment(self, page: Page, url: str, text: str) -> dict[str, Any]:
        """Comment on a video if the account is eligible (comment box reachable)."""
        await self.ensure_logged_in(page)
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        try:
            await page.evaluate(
                "document.getElementById('comments')?.scrollIntoView({behavior:'smooth'})")
        except Exception:
            pass
        await self.human_pause()
        box = await page.query_selector(
            "#contenteditable-root, ytd-comment-simplebox-renderer div[contenteditable='true']")
        if not box:
            raise RuntimeError(f"youtube comment box not found (may not be eligible) on {url}")
        await self.type_into(page, box, text)
        await self.human_pause()
        submit = await page.query_selector("#submit-button button, ytd-button-renderer#submit-button button")
        if not submit:
            raise RuntimeError("youtube comment submit button not found")
        await submit.click(timeout=8000)
        await asyncio.sleep(3.0)
        return {"status": "submitted", "url": url}
