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
        await page.evaluate("""() => {
          window.__calls = [];
          const of = window.fetch;
          window.fetch = function(...a) { window.__calls.push('fetch ' + String(a[0]).slice(0,80)); return of.apply(this, a); };
          const ox = XMLHttpRequest.prototype.open;
          XMLHttpRequest.prototype.open = function(m, u) { window.__calls.push('xhr ' + m + ' ' + String(u).slice(0,80)); return ox.apply(this, arguments); };
          window.addEventListener('error', e => window.__calls.push('ERR ' + e.message));
          window.addEventListener('unhandledrejection', e => window.__calls.push('REJ ' + String(e.reason).slice(0,120)));
        }""")
        fired = await page.evaluate("""() => {
          const btn = [...document.querySelectorAll('button')].find(e => e.offsetParent !== null && /submit review/i.test(e.textContent||''));
          const pk = Object.keys(btn).find(k => k.startsWith('__reactProps'));
          try { btn[pk].onClick({preventDefault(){}, stopPropagation(){}, target: btn, currentTarget: btn}); return 'fired'; } catch (e) { return 'err ' + e.message; }
        }""")
        print(fired, flush=True)
        await page.wait_for_timeout(8000)
        calls = await page.evaluate("() => window.__calls.slice(0, 30)")
        for c in calls: print("CALL:", c, flush=True)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
