from __future__ import annotations

import asyncio
from typing import Any

from bots.base import BaseBot, NeedsLogin
from playwright.async_api import Page


class RedditBot(BaseBot):
    LOGIN_URL = "https://old.reddit.com/login"
    HOME_URL = "https://old.reddit.com"

    async def is_logged_in(self, page: Page) -> bool:
        await page.goto(self.HOME_URL, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(2.0)
        try:
            user_link = await page.query_selector("#header-bottom-right .user a[href*='/user/']")
            if user_link:
                text = (await user_link.text_content() or "").strip()
                return bool(text) and text.lower() not in ("login", "register", "sign up")
            return await page.query_selector("a.login-required") is None and \
                await page.query_selector("#header-bottom-right .user") is not None
        except Exception:
            return False

    async def ensure_logged_in(self, page: Page) -> None:
        if await self.is_logged_in(page):
            return
        if not (self.username and self.password):
            raise NeedsLogin("reddit session not logged in and no credentials provided")
        await self.login(page, self.username, self.password)

    async def login(self, page: Page, username: str, password: str) -> None:
        await page.goto(self.LOGIN_URL, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        await self.human_type(page, "#user_login input[name='user']", username)
        await self.human_pause()
        await self.human_type(page, "#user_login input[name='passwd']", password)
        await self.human_pause()
        await self.human_click(page, "#login_form button[type='submit']")
        await page.wait_for_load_state("domcontentloaded", timeout=60000)
        await asyncio.sleep(3.0)
        if not await self.is_logged_in(page):
            raise NeedsLogin(f"reddit login failed for {username} (captcha/2FA possible)")

    async def post_comment(self, page: Page, permalink: str, text: str) -> dict[str, Any]:
        await self.ensure_logged_in(page)
        url = permalink if permalink.startswith("http") else f"https://old.reddit.com{permalink}"
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        box = await page.query_selector("form.usertext .usertext-edit textarea, "
                                        "form.usertext textarea")
        if not box:
            raise RuntimeError(f"comment box not found on {url}")
        await self.type_into(page, box, text)
        await self.human_pause()
        save = await page.query_selector("form.usertext button[type='submit']")
        if not save:
            raise RuntimeError("comment submit button not found")
        await save.click()
        await page.wait_for_load_state("domcontentloaded", timeout=60000)
        await asyncio.sleep(3.0)
        return {"status": "submitted", "url": url}

    async def create_post(self, page: Page, subreddit: str, title: str, body: str) -> dict[str, Any]:
        await self.ensure_logged_in(page)
        await page.goto(f"https://old.reddit.com/r/{subreddit}/submit",
                        wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        await self.human_type(page, "form.submit .usertext-edit textarea[name='text']", body)
        await self.human_pause()
        await self.human_type(page, "#title-field input[name='title'], input[name='title']", title)
        await self.human_pause()
        await self.human_click(page, "form.submit button[type='submit']")
        await page.wait_for_load_state("domcontentloaded", timeout=60000)
        await asyncio.sleep(3.0)
        return {"status": "submitted", "subreddit": subreddit}

    async def reply_to_inbox_notification(self, page: Page) -> dict[str, Any]:
        await self.ensure_logged_in(page)
        await page.goto("https://old.reddit.com/message/inbox/",
                        wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        return {"status": "stub", "inbox_items": await page.locator(".message").count()}
