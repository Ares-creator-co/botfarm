import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from octo_session import OctoSession

TEXT = "honestly this beats a night in town. did they do the flying displays or was it just everyone staring at owls getting emotional?"

async def main():
    await asyncio.sleep(450)
    async with OctoSession("f399774fddeb470bbff095be7d1d7912") as s:
        p = await s.new_page()
        await p.goto("https://old.reddit.com/r/CasualUK/comments/1ye9zf6/bazs_stag_at_a_cracking_owl_sanctuary/", wait_until="domcontentloaded")
        await p.wait_for_timeout(3000)
        me = await p.evaluate("fetch('/api/me.json',{credentials:'include'}).then(r=>r.json())")
        uh = (me.get("data") or {}).get("modhash", "")
        res = await p.evaluate("""async ({uh, text}) => {
            const fd = new FormData();
            fd.append('uh', uh); fd.append('thing_id', 't3_1ye9zf6'); fd.append('text', text);
            fd.append('api_type','json');
            const r = await fetch('/api/comment', {method:'POST', body: fd, credentials:'include'});
            return JSON.stringify(await r.json()).slice(0,300);
        }""", {"uh": uh, "text": TEXT})
        print("marco:", res)
        try:
            await p.close()
        except Exception:
            pass

asyncio.run(main())
