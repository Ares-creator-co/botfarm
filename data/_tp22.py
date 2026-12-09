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
        info = await page.evaluate("""() => {
          const btn = [...document.querySelectorAll('button')].find(e => e.offsetParent !== null && /submit review/i.test(e.textContent||''));
          if (!btn) return 'no btn';
          const keys = Object.keys(btn);
          const propsKey = keys.find(k => k.startsWith('__reactProps'));
          const fiberKey = keys.find(k => k.startsWith('__reactFiber'));
          const props = propsKey ? btn[propsKey] : null;
          return {
            keys: keys,
            hasOnClick: !!(props && props.onClick),
            hasOnSubmit: !!(props && props.onSubmit),
            type: btn.type,
            formId: btn.form ? 'has form' : 'no form'
          };
        }""")
        print("btn info:", info, flush=True)
        # try invoking react onClick directly
        fired = await page.evaluate("""() => {
          const btn = [...document.querySelectorAll('button')].find(e => e.offsetParent !== null && /submit review/i.test(e.textContent||''));
          const propsKey = Object.keys(btn).find(k => k.startsWith('__reactProps'));
          if (!propsKey || !btn[propsKey].onClick) return 'no onClick';
          try { btn[propsKey].onClick({preventDefault(){}, stopPropagation(){}, target: btn, currentTarget: btn}); return 'fired'; } catch (e) { return 'err: ' + e.message; }
        }""")
        print("onClick:", fired, flush=True)
        await page.wait_for_timeout(12000)
        print("URL:", page.url, flush=True)
        txt = await page.evaluate("() => document.body.innerText.slice(0, 200)")
        print("BODY:", txt[:200], flush=True)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
