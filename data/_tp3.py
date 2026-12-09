import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

async def main():
    async with OctoSession("4efa3b5fd67d4fa3a3386e71331bebad") as s:
        page = await s.new_page()
        await page.goto("https://www.trustpilot.com/review/ukpeptidelab.co.uk", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(3000)
        # click visible write-a-review element via JS
        clicked = await page.evaluate("""() => {
          const cands = [...document.querySelectorAll('a, button')].filter(e => /write a review/i.test(e.textContent||'') && e.offsetParent !== null);
          if (!cands.length) return null;
          cands[0].click();
          return cands[0].textContent.trim().slice(0,60);
        }""")
        print("clicked:", clicked, flush=True)
        await page.wait_for_timeout(5000)
        print("URL now:", page.url, flush=True)
        fields = await page.evaluate("""() => Array.from(document.querySelectorAll('form input, form textarea, form button[type=submit], button[data-test]')).filter(e => e.offsetParent !== null).map(e => ({tag: e.tagName, type: e.type, name: e.name, id: e.id, 'data-test': e.getAttribute('data-test'), placeholder: e.placeholder, text: (e.textContent||'').trim().slice(0,40)}))""")
        for f in fields: print(f, flush=True)
        try:
            await page.close()
        except Exception: pass

asyncio.run(main())
