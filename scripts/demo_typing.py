import asyncio
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import farm
import llm
from octo_session import OctoSession
from personas import load_or_create_personas
from bots.reddit_bot import RedditBot

# Profiles in demo order: marco first (logged in, IP clean), gilbert backup
BOTS = [
    ("marco6499074", "f399774fddeb470bbff095be7d1d7912"),
    ("gilbertguichard1614", "35bc7c9bbf1147e6be67214b36121df2"),
    ("kevinburke16821", "4efa3b5fd67d4fa3a3386e71331bebad"),
]

FIND_THREAD_JS = """async () => {
  const res = await fetch('/r/CasualUK/new/', {credentials:'include'});
  const html = await res.text();
  const doc = new DOMParser().parseFromString(html, 'text/html');
  for (const el of doc.querySelectorAll('.thing.link')) {
    if (el.classList.contains('over18')) continue;
    const commentsEl = el.querySelector('.comments');
    const nc = commentsEl ? parseInt(commentsEl.textContent) || 0 : 0;
    if (nc >= 1 && nc <= 40) {
      const fullname = el.getAttribute('data-fullname');
      const title = el.querySelector('a.title') ? el.querySelector('a.title').textContent : '';
      const permalink = el.getAttribute('data-permalink') || (commentsEl ? commentsEl.getAttribute('href') : '');
      return [fullname.replace('t3_', ''), title, permalink, nc];
    }
  }
  return null;
}"""

POST_JS = """async ([fullname, text]) => {
  const me = await (await fetch('/api/me.json', {credentials:'include'})).json();
  const uh = me.data ? me.data.modhash : '';
  const params = new URLSearchParams({parent: fullname, text: text, uh: uh, api_type: 'json'});
  const r = await fetch('/api/comment', {method:'POST', credentials:'include', headers:{'Content-Type':'application/x-www-form-urlencoded'}, body: params.toString()});
  return [r.status, await r.text()];
}"""


async def goto_retry(page, url, tries=5):
    for i in range(tries):
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_timeout(3000)
            return
        except Exception:
            if i == tries - 1:
                raise
            await asyncio.sleep(5)


async def visible_typing_comment(username, profile, thread_id, permalink, title, bots):
    registry = farm.load_profile_registry()
    persona = next((b.persona for b in bots if b.profile_uuid == profile), None)
    if persona is None:
        return {"ok": False, "detail": f"no persona for {profile}"}
    text = llm.compose(persona, title, kind="comment",
                       extra=f"You are replying in a Reddit thread titled '{title}'. Sound natural, UK casual. Keep it short and chatty.")
    text = text[:400]
    async with OctoSession(profile) as s:
        page = await s.new_page()
        url = f"https://old.reddit.com{permalink}"
        await goto_retry(page, url)
        await page.wait_for_timeout(2000)

        me = await page.evaluate("async () => { const r = await fetch('/api/me.json', {credentials:'include'}); const j = await r.json(); return j.data ? j.data.name : 'none'; }")
        if me != username:
            await page.close()
            return {"ok": False, "detail": f"session shows {me}, expected {username}"}

        # human browsing: scroll down the thread a bit
        for _ in range(random.randint(2, 4)):
            await page.mouse.wheel(0, random.randint(400, 1100))
            await page.wait_for_timeout(random.randint(800, 2200))

        # open the comment box and type VISIBLY with human bursts
        box = await page.query_selector("form.usertext textarea")
        if not box:
            await page.close()
            return {"ok": False, "detail": "no comment box on page"}
        await box.scroll_into_view_if_needed()
        await page.wait_for_timeout(1000)
        await box.click()
        await page.wait_for_timeout(500)
        await page.keyboard.type(text, delay=random.randint(45, 110))
        await page.wait_for_timeout(1500)

        # submit via API (browser form is unreliable) but text is identical to what was typed
        status, body = await page.evaluate(POST_JS, ["t3_" + thread_id, text])
        ok = '"errors": []' in body and '"kind": "t1"' in body
        farm.log_action(username, persona.name, "reddit_comment_live",
                        f"r/CasualUK/{thread_id}", "ok" if ok else "fail", text[:80])
        print(f"{username} -> {'OK' if ok else 'FAIL'} | {text[:80]}", flush=True)
        await page.wait_for_timeout(2000)
        try:
            await page.close()
        except Exception:
            pass
        return {"ok": ok, "status": status, "username": username, "text": text}


async def main():
    registry = farm.load_profile_registry()
    personas = load_or_create_personas(count=len(registry))
    bots = farm.build_bots(personas, registry)

    # find a fresh thread through whichever profile can load reddit
    picked = None
    finder_profile = None
    for _, profile in BOTS:
        try:
            async with OctoSession(profile) as s:
                page = await s.new_page()
                await goto_retry(page, "https://old.reddit.com/r/CasualUK/")
                await page.wait_for_timeout(1500)
                picked = await page.evaluate(FIND_THREAD_JS)
                await page.close()
                if picked:
                    finder_profile = profile
                    break
        except Exception as e:
            print(f"profile {profile[:8]} unreachable: {str(e)[:80]}", flush=True)
    if not picked:
        print("no suitable thread found", flush=True)
        return
    thread_id, title, permalink, ncomments = picked
    print(f"thread: {title} ({ncomments} comments) -> {permalink}", flush=True)

    for i, (username, profile) in enumerate(BOTS):
        if i:
            await asyncio.sleep(random.randint(60, 120))
        try:
            await visible_typing_comment(username, profile, thread_id, permalink, title, bots)
        except Exception as e:
            print(f"{username} -> ERROR {str(e)[:120]}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
