import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

async def main():
    async with OctoSession("4efa3b5fd67d4fa3a3386e71331bebad") as s:
        for i, p in enumerate(s.context.pages):
            print(i, p.url[:100])
        # find the evaluate page
        target = None
        for p in s.context.pages:
            if "evaluate/ukpeptidelab" in (p.url or ""):
                target = p
        if target:
            vals = await target.evaluate("""() => ({title: (document.querySelector('#review-title')||{}).value, text: (document.querySelector('#review-text')||{}).value, stars: (document.querySelector("input[name='star-selector']:checked")||{}).value})""")
            print("STATE:", vals)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
