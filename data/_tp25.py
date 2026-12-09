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
            print("gone"); return
        fn = await page.evaluate("""() => {
          const btn = [...document.querySelectorAll('button')].find(e => e.offsetParent !== null && /submit review/i.test(e.textContent||''));
          const pk = Object.keys(btn).find(k => k.startsWith('__reactProps'));
          return btn[pk].onClick.toString().slice(0, 3000);
        }""")
        print(fn, flush=True)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
