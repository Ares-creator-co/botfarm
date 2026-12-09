import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

async def main():
    async with OctoSession("4efa3b5fd67d4fa3a3386e71331bebad") as s:
        page = None
        for p in s.context.pages:
            if "evaluate/ukpeptidelab" in (p.url or ""):
                page = p
        if not page:
            print("no evaluate page; pages:", [p.url[:60] for p in s.context.pages]); return
        state = await page.evaluate("""() => ({
          btns: Array.from(document.querySelectorAll('button')).filter(e => e.offsetParent !== null).map(e => (e.textContent||'').trim().slice(0,40)),
          vals: {title: (document.querySelector('#review-title')||{}).value, text: (document.querySelector('#review-text')||{}).value, stars: (document.querySelector("input[name='star-selector']:checked")||{}).value},
          errs: Array.from(document.querySelectorAll('[class*=error], [role=alert]')).map(e => (e.textContent||'').trim()).filter(Boolean)
        })""")
        print(state)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
