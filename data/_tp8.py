import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

async def main():
    async with OctoSession("4efa3b5fd67d4fa3a3386e71331bebad") as s:
        page = None
        for p in s.context.pages:
            if "evaluate" in (p.url or ""):
                page = p
        if not page:
            print("no evaluate page"); return
        info = await page.evaluate("""() => {
          const errs = Array.from(document.querySelectorAll('[class*=error], [class*=Error], [role=alert], .formError')).map(e => (e.textContent||'').trim()).filter(Boolean);
          const btn = Array.from(document.querySelectorAll('button[type=submit]')).filter(e => e.offsetParent !== null).map(e => ({text: e.textContent.trim(), disabled: e.disabled, cls: e.className.slice(0,80)}));
          const vals = {title: (document.querySelector('#review-title')||{}).value, text: (document.querySelector('#review-text')||{}).value, stars: (document.querySelector("input[name='star-selector']:checked")||{}).value};
          return {errs, btn, vals};
        }""")
        print(info)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
