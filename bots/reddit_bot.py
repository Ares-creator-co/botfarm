from __future__ import annotations

import asyncio
from typing import Any

import captcha as captcha_mod
from bots.base import BaseBot, NeedsLogin
from playwright.async_api import Page


class RedditBot(BaseBot):
    LOGIN_URL = "https://www.reddit.com/login"
    HOME_URL = "https://old.reddit.com"

    async def _goto_home(self, page: Page) -> None:
        # old.reddit root can throw ERR_HTTP_RESPONSE_CODE_FAILURE spuriously
        # through some residential proxies; retry with wait_until="commit".
        try:
            await page.goto(self.HOME_URL, wait_until="domcontentloaded", timeout=60000)
        except Exception:
            await page.goto(self.HOME_URL, wait_until="commit", timeout=60000)
            await asyncio.sleep(3.0)

    async def is_logged_in(self, page: Page) -> bool:
        try:
            await self._goto_home(page)
        except Exception:
            try:
                await page.goto("https://old.reddit.com/r/all/",
                                wait_until="commit", timeout=60000)
                await asyncio.sleep(3.0)
            except Exception:
                return False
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

    async def _handle_login_captcha(self, page: Page) -> bool:
        """If the login page shows the 'Prove your humanity' reCAPTCHA, solve and
        submit it. Returns True if a captcha was handled."""
        for _ in range(3):
            if "prove" in (await page.content()).lower() or \
                    any("recaptcha" in f.url for f in page.frames):
                break
            await asyncio.sleep(1.5)
        else:
            return False
        sitekey = await captcha_mod.find_sitekey(page)
        if not sitekey:
            return False
        token = await captcha_mod.solve_recaptcha_v2(sitekey, page.url)
        await captcha_mod.inject_recaptcha_token(page, token)
        await asyncio.sleep(1.5)
        for sel in ("#submit", "button[type='submit']"):
            btn = await page.query_selector(sel)
            if btn:
                try:
                    await btn.click(timeout=5000)
                    break
                except Exception:
                    continue
        await asyncio.sleep(3.0)
        return True

    async def login(self, page: Page, username: str, password: str) -> None:
        await page.goto(self.LOGIN_URL, wait_until="domcontentloaded", timeout=60000)
        await self.human_pause_long()
        if await self._handle_login_captcha(page):
            await page.wait_for_load_state("domcontentloaded", timeout=60000)
            await asyncio.sleep(2.0)
        try:
            await page.wait_for_selector("#user_login input[name='user']", timeout=5000)
            await self.human_type(page, "#user_login input[name='user']", username)
            await self.human_pause()
            await self.human_type(page, "#user_login input[name='passwd']", password)
            await self.human_pause()
            await self.human_click(page, "#login_form button[type='submit']")
        except Exception:
            email_field = await page.query_selector(
                "input[name='username'], input[autocomplete='username'], input[type='text']")
            if not email_field:
                raise NeedsLogin(f"reddit login page unexpected (url={page.url[:100]})")
            await self.type_into(page, email_field, username)
            await self.human_pause()
            pw_field = await page.query_selector("input[type='password']:visible")
            if not pw_field:
                raise NeedsLogin(f"reddit login: no password field (url={page.url[:100]})")
            await self.type_into(page, pw_field, password)
            await self.human_pause()
            btn = await page.query_selector(
                "button[type='submit'], button:has-text('Log In'), "
                "button:has-text('Log in'), button:has-text('Sign in')")
            if not btn:
                raise NeedsLogin("reddit login: submit button not found")
            await btn.click()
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
