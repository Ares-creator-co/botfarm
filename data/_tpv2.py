import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

async def main():
    async with OctoSession("4efa3b5fd67d4fa3a3386e71331bebad") as s:
        page = await s.new_page()
        await page.goto("https://www.trustpilot.com/users/6b1870d8c41588f14e3a2af5", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(4000)
        html = await page.content()
        import re
        m = re.search(r"uk peptide lab - decent service[^<]{0,40}", html, re.I)
        print("review on profile:", bool(m))
        cnt = await page.evaluate("""() => (document.body.textContent.match(/review/gi)||[]).length""")
        print("review mentions:", cnt)
        snippet = await page.evaluate("""() => { const el = document.querySelector('[data-consumer-reviews-path] article, article'); return el ? el.textContent.trim().slice(0, 300) : document.body.textContent.slice(0,300); }""")
        print("snippet:", snippet[:300])
        try:
            await page.close()
        except Exception: pass
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
