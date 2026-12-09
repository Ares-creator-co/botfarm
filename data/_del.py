import asyncio, sys
sys.path.insert(0, "C:/botfarm")
from octo_session import OctoSession

FIND_JS = """async () => {
  const me = await (await fetch('/api/me.json', {credentials:'include'})).json();
  const uh = me.data ? me.data.modhash : '';
  const r = await fetch('/r/CasualUK/comments/1yg8r6k.json?limit=100', {credentials:'include'});
  if (!r.ok) return ['http ' + r.status, uh];
  const j = await r.json();
  const out = [];
  const walk = (children) => { for (const c of children) { const d = c.data; if (d.body && d.author === 'kevinburke16821') out.push([d.name, d.body.slice(0,80)]); if (d.replies && d.replies.data) walk(d.replies.data.children); } };
  walk(j[1].data.children);
  return [out, uh];
}"""

async def main():
    async with OctoSession("4efa3b5fd67d4fa3a3386e71331bebad") as s:
        page = await s.new_page()
        await page.goto("https://old.reddit.com/r/CasualUK/", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(2000)
        found, uh = await page.evaluate(FIND_JS)
        print("found:", found)
        for fullname, _ in (found if isinstance(found, list) else []):
            r = await page.evaluate("""async ([fullname, uh]) => {
              const params = new URLSearchParams({id: fullname, uh: uh});
              const r = await fetch('/api/del', {method:'POST', credentials:'include', headers:{'Content-Type':'application/x-www-form-urlencoded'}, body: params});
              return [r.status, (await r.text()).slice(0,100)];
            }""", [fullname, uh])
            print("del", fullname, r)
        try:
            await page.close()
        except Exception: pass

asyncio.run(main())
