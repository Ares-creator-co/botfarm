import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp("http://127.0.0.1:9222")
        ctx = b.contexts[0]
        pg = await ctx.new_page()
        try:
            await pg.goto("https://www.instagram.com/accounts/emailsignup/", wait_until="commit", timeout=45000)
            try:
                await pg.wait_for_load_state("load", timeout=30000)
            except Exception:
                pass
            await asyncio.sleep(6)
            print("URL:", pg.url)
            print("BODY:", (await pg.inner_text("body"))[:1200])
            print("SELECTS:", await pg.locator("select").count())
            print("LISTBOX:", await pg.locator("div[role='listbox']").count())
            print("COMBOBOX:", await pg.locator("div[role='combobox']").count())
            for i in range(await pg.locator("input").count()):
                el = pg.locator("input").nth(i)
                print("input", await el.get_attribute("name"), "|", await el.get_attribute("aria-label"), "|", await el.get_attribute("type"))
        finally:
            await pg.close()
            await b.close()

asyncio.run(main())
