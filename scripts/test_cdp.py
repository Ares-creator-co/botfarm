import asyncio
from playwright.async_api import async_playwright

WS = "http://127.0.0.1:9222"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(WS)
        ctx = browser.contexts[0]
        page = await ctx.new_page()
        await page.goto("https://mail.google.com", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(5000)
        title = await page.title()
        url = page.url
        email = ""
        logged_in = "mail.google.com" in url and "/mail/" in url
        try:
            el = await page.query_selector('a[href*="SignOutOptions"], img[alt*="account"], [aria-label*="Google Account"]')
            if el:
                email = (await el.get_attribute("aria-label") or "")[:80]
        except Exception:
            pass
        print(f"title={title!r}")
        print(f"url={url}")
        print(f"logged_in={logged_in}")
        print(f"account_label={email!r}")
        await page.close()

asyncio.run(main())
