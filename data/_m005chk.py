import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession
import json
from pathlib import Path

reg = json.loads(Path(r"C:\botfarm\data\profiles.json").read_text(encoding="utf-8"))
UUID = next(p["uuid"] for p in reg if (p.get("email") or "").lower() == "maxnash6653@gmail.com")

async def main():
    async with OctoSession(UUID) as s:
        page = await s.new_page()
        try:
            await page.goto("https://mail.google.com/", wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_timeout(4000)
            url = page.url
            print("LOGGED IN" if (url.startswith("https://mail.google.com") and "/mail/" in url) else f"NOT LOGGED IN: {url[:80]}")
        except Exception as e:
            print("nav fail:", str(e)[:80])
        try:
            await page.close()
        except Exception:
            pass

asyncio.run(main())
