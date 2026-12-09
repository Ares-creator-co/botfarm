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
        # find recaptcha iframe and click the anchor checkbox
        frames = page.frames
        rec = [f for f in frames if "recaptcha" in (f.url or "")]
        print("recaptcha frames:", len(rec))
        if rec:
            f = rec[0]
            anchor = await f.query_selector("#recaptcha-anchor")
            if anchor:
                checked = await anchor.get_attribute("aria-checked")
                print("anchor checked:", checked)
                if checked != "true":
                    await anchor.click()
                    print("clicked anchor")
                    await asyncio.sleep(6)
                    checked = await anchor.get_attribute("aria-checked")
                    print("after click checked:", checked)
                    if checked == "true":
                        print("SOLVED without image challenge")
                    else:
                        print("IMAGE CHALLENGE shown - hand-solve needed")
        await asyncio.sleep(2)
        print("main url now:", page.url[:90])

asyncio.run(main())
