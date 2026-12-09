from __future__ import annotations

import asyncio
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from typing import Any

from playwright.async_api import Page, TimeoutError as PWTimeout

PROFILES: list[tuple[str, int]] = [
    ("4efa3b5fd67d4fa3a3386e71331bebad", 9222),
    ("f399774fddeb470bbff095be7d1d7912", 9223),
]

LOGIN_URL = "https://www.tiktok.com/login"
GOOGLE_SEL = (
    "button:has-text('Continue with Google'), "
    "div:has-text('Continue with Google'), "
    "[data-e2e*='google'], "
    "img[alt*='Google'], "
    "button:has-text('Google')"
)
AVATAR_SEL = (
    "img[data-e2e='profile-icon'], "
    "[data-e2e='profile-icon'], "
    "[data-e2e='nav-profile'], "
    "button[aria-label*='profile' i]"
)
ACCOUNT_ROW_SEL = "div[role='link'], div[data-identifier], div[jsname][role='link']"
CONSENT_SEL = (
    "button:has-text('Continue'), "
    "button:has-text('Allow'), "
    "#submit_approve_access, "
    "div[role='button']:has-text('Continue')"
)


async def goto_robust(page: Page, url: str) -> None:
    for attempt in range(3):
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            return
        except Exception as exc:
            msg = str(exc)
            if "ERR_HTTP_RESPONSE_CODE_FAILURE" in msg or attempt == 2:
                if attempt == 2:
                    try:
                        await page.goto(url, wait_until="commit", timeout=60000)
                        return
                    except Exception:
                        pass
                raise
            await asyncio.sleep(3.0)


async def close_cookie_banner(page: Page) -> None:
    for text in ("Accept all", "Allow all", "Accept All"):
        try:
            btn = page.locator(f"button:has-text('{text}')").first
            await btn.click(timeout=3000)
            await asyncio.sleep(1.0)
            return
        except Exception:
            continue


async def find_google_option(page: Page):
    for _ in range(10):
        try:
            el = page.locator(GOOGLE_SEL).first
            if await el.count() and await el.is_visible():
                return el
        except Exception:
            pass
        await asyncio.sleep(1.0)
    return None


async def handle_google(page: Page) -> None:
    popup: Page | None = None
    try:
        async with asyncio.timeout(20):
            popup = await page.context.wait_for_event("page", timeout=20000)
    except Exception:
        popup = None
    gpage = popup if popup else page
    try:
        await gpage.wait_for_load_state("domcontentloaded", timeout=30000)
    except Exception:
        pass
    await asyncio.sleep(3.0)
    for _ in range(20):
        if "accounts.google.com" in gpage.url:
            break
        await asyncio.sleep(1.0)
    # pick the first account row
    try:
        await gpage.wait_for_selector(ACCOUNT_ROW_SEL, timeout=20000)
        await asyncio.sleep(1.5)
        rows = gpage.locator(ACCOUNT_ROW_SEL)
        n = await rows.count()
        clicked = False
        for i in range(n):
            row = rows.nth(i)
            try:
                if await row.is_visible():
                    await row.click(timeout=8000)
                    clicked = True
                    break
            except Exception:
                continue
        if not clicked:
            await gpage.locator(ACCOUNT_ROW_SEL).first.click(timeout=8000)
        await asyncio.sleep(3.0)
    except Exception:
        pass
    # consent screens: click Continue/Allow up to a few times
    for _ in range(4):
        if "tiktok.com" in gpage.url and "accounts.google" not in gpage.url:
            break
        try:
            btn = gpage.locator(CONSENT_SEL).first
            if await btn.count() and await btn.is_visible():
                await btn.click(timeout=8000)
                await asyncio.sleep(3.0)
            else:
                break
        except Exception:
            break
    try:
        await gpage.close()
    except Exception:
        pass


async def verify(page: Page) -> tuple[bool, str]:
    try:
        await goto_robust(page, "https://www.tiktok.com/")
    except Exception:
        pass
    await asyncio.sleep(5.0)
    for _ in range(6):
        for sel in AVATAR_SEL.split(", "):
            try:
                el = page.locator(sel).first
                if await el.count() and await el.is_visible():
                    return True, f"found selector {sel}"
            except Exception:
                continue
        await asyncio.sleep(2.0)
    return False, f"no avatar selector matched (url={page.url[:100]})"


async def run_profile(profile_id: str, port: int) -> None:
    from playwright.async_api import async_playwright

    label = f"[{profile_id[:8]}...:{port}]"
    print(f"\n===== {label} =====")
    async with async_playwright() as pw:
        browser = await pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
        ctx = browser.contexts[0]
        page = await ctx.new_page()
        result: dict[str, Any] = {"profile": profile_id, "port": port}
        check_only = "--check" in sys.argv
        try:
            if not check_only:
                await goto_robust(page, LOGIN_URL)
                await asyncio.sleep(5.0)
                await close_cookie_banner(page)
                el = await find_google_option(page)
                if el is None:
                    result.update(status="FAIL", evidence="Google option not found on login page")
                else:
                    await el.click(timeout=10000)
                    await handle_google(page)
                    await asyncio.sleep(5.0)
                    ok, evidence = await verify(page)
                    result.update(status="PASS" if ok else "FAIL", evidence=evidence)
        except Exception as exc:
            result.update(status="FAIL", evidence=f"exception: {exc!r}")
            traceback.print_exc()
        print(f"RESULT {label}: {result.get('status', 'SKIPPED')} | {result.get('evidence', '-')}")
        # TikTokBot check_login
        try:
            from bots.tiktok_bot import TikTokBot

            bot = TikTokBot.__new__(TikTokBot)
            info = await bot.check_login(page)
            print(f"TikTokBot.check_login -> {info}")
        except Exception as exc:
            print(f"TikTokBot.check_login -> exception: {type(exc).__name__}: {exc}")
        finally:
            try:
                await page.close()
            except Exception:
                pass


async def main() -> None:
    for profile_id, port in PROFILES:
        await run_profile(profile_id, port)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
