import asyncio
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, "C:\\botfarm")

import farm
import llm
from octo_session import OctoSession
from personas import load_or_create_personas

PROFILES = {
    "kevinburke16821": "4efa3b5fd67d4fa3a3386e71331bebad",
    "marco6499074": "f399774fddeb470bbff095be7d1d7912",
}

ME_JS = ("async () => { const r = await fetch('/api/me.json', "
         "{credentials:'include'}); const j = await r.json(); "
         "return j.data ? j.data.name : 'none'; }")

FIND_JS = ("async () => { const r = await fetch('/r/CasualUK/new.json?limit=25', "
           "{credentials:'include'}); const j = await r.json(); "
           "for (const c of j.data.children) { const d = c.data; "
           "if (d.over_18) continue; const nc = d.num_comments || 0; "
           "if (nc >= 1 && nc <= 40) return [d.id, d.title, d.permalink, d.num_comments]; } "
           "return null; }")

POST_JS = ("async (args) => { const me = await (await fetch('/api/me.json', "
           "{credentials:'include'})).json(); const uh = me.data ? me.data.modhash : ''; "
           "const p = new URLSearchParams({parent: args[0], text: args[1], uh: uh, "
           "api_type: 'json'}); const r = await fetch('/api/comment', "
           "{method:'POST', credentials:'include', "
           "headers:{'Content-Type':'application/x-www-form-urlencoded'}, "
           "body: p.toString()}); return [r.status, await r.text()]; }")


async def goto_retry(page, url, tries=3):
    for i in range(tries):
        try:
            await page.goto(url, wait_until="commit", timeout=60000)
            await page.wait_for_timeout(3000)
            return
        except Exception:
            if i == tries - 1:
                raise
            await asyncio.sleep(5)


async def comment(username, profile, thread_id, title, topic, bots):
    persona = next((b.persona for b in bots if b.profile_uuid == profile), None)
    if persona is None:
        return {"ok": False, "detail": f"no persona for {profile}"}
    text = llm.compose(persona, topic, kind="comment",
                       extra=f"You are replying in a Reddit thread titled '{title}'. Sound natural, UK casual.")
    async with OctoSession(profile) as s:
        page = await s.new_page()
        await goto_retry(page, "https://old.reddit.com/r/CasualUK/")
        me = await page.evaluate(ME_JS)
        if me != username:
            await page.close()
            return {"ok": False, "detail": f"session shows {me}, expected {username}"}
        status, body = await page.evaluate(POST_JS, ["t3_" + thread_id, text])
        ok = '"errors": []' in body and "ratelimit" not in body
        result = {"ok": ok, "status": status, "body": body[:200], "text": text,
                  "username": username, "thread": thread_id}
        try:
            await page.close()
        except Exception:
            pass
        return result


async def main():
    registry = farm.load_profile_registry()
    personas = load_or_create_personas(count=len(registry))
    bots = farm.build_bots(personas, registry)
    async with OctoSession(PROFILES["kevinburke16821"]) as s:
        page = await s.new_page()
        await goto_retry(page, "https://old.reddit.com/r/CasualUK/")
        picked = await page.evaluate(FIND_JS)
        try:
            await page.close()
        except Exception:
            pass
    if not picked:
        print("no suitable fresh thread found")
        return
    thread_id, title, permalink, ncomments = picked
    print(f"thread: {title} ({ncomments} comments) -> {permalink}", flush=True)

    topic = title
    extra = f"You are replying in a Reddit thread titled '{title}'. Sound natural, UK casual."
    for i, (username, profile) in enumerate(PROFILES.items()):
        if i:
            await asyncio.sleep(120 + random.randint(0, 120))
        result = await comment(username, profile, thread_id, title, topic, bots)
        bot = next((b for b in bots if b.profile_uuid == profile), bots[0])
        farm.log_action(farm.bot_label(bot), bot.persona.name, "reddit_comment",
                        f"r/CasualUK/{thread_id}", "ok" if result["ok"] else "fail",
                        (result.get("text") or str(result.get("body", "")))[:80])
        print(username, "->", "OK" if result["ok"] else "FAIL", "|",
              (result.get("text") or result.get("body", ""))[:90], flush=True)

    print(json.dumps({"thread": permalink}, indent=2), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
