import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

async def main():
    async with OctoSession("4efa3b5fd67d4fa3a3386e71331bebad") as s:
        page = await s.new_page()
        await page.goto("https://www.trustpilot.com/review/ukpeptidelab.co.uk", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(4000)
        html = await page.content()
        print("arisht review visible:", "arisht jam Loria" in html)
        print("review text visible:", "proper quick actually" in html)
        title = await page.title()
        print("title:", title[:80])
        try:
            await page.close()
        except Exception: pass
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
