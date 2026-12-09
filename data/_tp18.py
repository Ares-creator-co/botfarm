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
        info = await page.evaluate("""() => ({
          grecaptcha: typeof window.grecaptcha,
          recaptchaReady: (typeof window.grecaptcha !== 'undefined') ? String(window.grecaptcha.readyState ?? 'n/a') : null,
          iframes: Array.from(document.querySelectorAll('iframe')).map(f => (f.src||'').slice(0,90)),
          scripts: Array.from(document.querySelectorAll('script[src]')).map(s => s.src).filter(x => /recaptcha|captcha|challenge/i.test(x)),
          formCount: document.querySelectorAll('form').length,
          submitType: (document.querySelector("button[type=submit]")||{}).type
        })""")
        print(info)
        try:
            await s.browser.close()
        except Exception: pass

asyncio.run(main())
