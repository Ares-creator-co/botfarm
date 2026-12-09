import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

async def main():
    async with OctoSession("4efa3b5fd67d4fa3a3386e71331bebad") as s:
        page = None
        for p in s.context.pages:
            if "evaluate/ukpeptidelab" in (p.url or ""):
                page = p
        if page is None:
            print("gone"); return
        btns = await page.evaluate("""() => Array.from(document.querySelectorAll('button')).map(e => ({text: (e.textContent||'').trim().slice(0,50), 'data-test': e.getAttribute('data-test'), type: e.type, visible: e.offsetParent !== null, cls: (e.className||'').slice(0,60)}))""")
        for b in btns: print(b)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
