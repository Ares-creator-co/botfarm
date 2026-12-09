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
            print("no page"); return
        diag = await page.evaluate("""() => {
          const f = document.querySelector('form');
          const d = document.querySelector('#review-date-of-experience');
          return {
            formValid: f ? f.checkValidity() : null,
            dateVal: d ? d.value : null,
            dateRequired: d ? d.required : null,
            checked: Array.from(document.querySelectorAll('input[type=checkbox]')).map(b => b.checked),
            btnDisabled: (document.querySelector('button[type=submit]')||{}).disabled
          };
        }""")
        print("DIAG:", diag, flush=True)
        # click and watch
        btn = await page.query_selector("button[type='submit']")
        await btn.click()
        await page.wait_for_timeout(4000)
        errs = await page.evaluate("""() => Array.from(document.querySelectorAll('[class*=error], [role=alert], [class*=message]')).map(e => (e.textContent||'').trim()).filter(Boolean)""")
        print("errs:", errs[:5], flush=True)
        print("URL:", page.url, flush=True)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
