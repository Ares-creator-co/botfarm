import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

async def main():
    async with OctoSession("4efa3b5fd67d4fa3a3386e71331bebad") as s:
        page = await s.new_page()
        await page.goto("https://www.trustpilot.com/signup", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(3000)
        els = await page.evaluate("""() => Array.from(document.querySelectorAll('button, a')).map(e => ({tag: e.tagName, text: (e.textContent||'').trim().slice(0,60), href: e.getAttribute('href'), id: e.id, name: e.getAttribute('name'), 'data-test': e.getAttribute('data-test')})).filter(x => x.text)""")
        for f in els[:40]: print(f)
        try:
            await page.close()
        except Exception: pass

asyncio.run(main())
