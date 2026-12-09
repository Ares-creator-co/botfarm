import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession
import json
from pathlib import Path

reg = json.loads(Path(r"C:\botfarm\data\profiles.json").read_text(encoding="utf-8"))
UUID = next(p["uuid"] for p in reg if (p.get("email") or "").lower() == "maxnash6653@gmail.com")

async def main():
    async with OctoSession(UUID) as s:
        page = None
        for p in s.context.pages:
            if "accounts.google.com" in (p.url or ""):
                page = p
        if not page:
            print("no signin page"); return
        for i, f in enumerate(page.frames):
            print(i, (f.url or "")[:100])
        for f in page.frames:
            if "recaptcha" not in (f.url or ""):
                continue
            info = await f.evaluate("""() => ({
                anchor: !!document.querySelector('#recaptcha-anchor'),
                imgs: Array.from(document.querySelectorAll('img')).map(i => (i.src||'').slice(0,60)).slice(0,5),
                text: document.body.innerText.slice(0,150)
            })""")
            print("frame:", f.url[:60], info)
        await asyncio.sleep(1)
        print("main url:", page.url[:90])

asyncio.run(main())
