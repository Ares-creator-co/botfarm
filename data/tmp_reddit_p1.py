import asyncio
import sys
sys.path.insert(0, r"C:\botfarm")
from octo_session import OctoSession


async def main():
    async with OctoSession("4efa3b5fd67d4fa3a3386e71331bebad", keep_running=True) as ses:
        p = await ses.new_page()
        await p.goto("https://old.reddit.com/r/all", wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(3)
        user = await p.query_selector("#header-bottom-right .user a[href*='/user/']")
        if user:
            t = (await user.text_content() or "").strip()
            print("ok, user =", t)
        else:
            lr = await p.query_selector("a.login-required")
            u = await p.query_selector("#header-bottom-right .user")
            print("needs-login" if lr or not u else "ok", "login-required:", bool(lr), "user-el:", bool(u))
        await p.close()

asyncio.run(main())
