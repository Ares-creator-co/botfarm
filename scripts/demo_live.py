import asyncio
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import farm
import llm
from playwright.async_api import Page

from octo_session import OctoSession
from personas import load_or_create_personas

PROFILES = {
    "marco6499074": "f399774fddeb470bbff095be7d1d7912",
    "gilbertguichard1614": "35bc7c9bbf1147e6be67214b36121df2",
}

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


async def bot_comment(username: str, profile: str, thread_id: str, title: str,
                      topic: str, extra: str, bots=None) -> dict:
    registry = farm.load_profile_registry()
    persona = next((b.persona for b in bots if b.profile_uuid == profile), None)
    if persona is None:
        return {"ok": False, "detail": f"no persona for {profile}"}
    text = llm.compose(persona, topic, kind="comment", extra=extra)
    async with OctoSession(profile) as s:
        try:
            page = await s.new_page()
            await goto_retry(page, "https://old.reddit.com/r/CasualUK/")
            await page.wait_for_timeout(1500)
        except Exception as e:
            try:
                await page.close()
            except Exception:
                pass
            return {"ok": False, "detail": f"nav failed: {e}"}
        me = await page.evaluate("async () => { const r = await fetch('/api/me.json', {credentials:'include'}); const j = await r.json(); return j.data ? j.data.name : 'none'; }")
        if me != username:
            await page.close()
            return {"ok": False, "detail": f"session shows {me}, expected {username}"}
        status, body = await page.evaluate(POST_JS, ["t3_" + thread_id, text])
        ok = '"errors": []' in body and '"kind": "t1"' in body
        result = {"ok": ok, "status": status, "body": body[:200], "text": text,
                  "username": username, "thread": thread_id}
        try:
            await page.close()
        except Exception:
            pass
        return result


async def goto_retry(page: Page, url: str, tries: int = 5) -> None:
    for i in range(tries):
        try:
            await page.goto(url, wait_until="commit", timeout=60000)
            await page.wait_for_timeout(3000)
            return
        except Exception:
            if i == tries - 1:
                raise
            await asyncio.sleep(8 + 7 * i)


async def main() -> None:
    registry = farm.load_profile_registry()
    personas = load_or_create_personas(count=len(registry))
    bots = farm.build_bots(personas, registry)
    async with OctoSession(next(iter(PROFILES.values()))) as s:
        page = await s.new_page()
        await goto_retry(page, "https://old.reddit.com/r/CasualUK/")
        await page.wait_for_timeout(1500)
        picked = await page.evaluate(FIND_THREAD_JS)
        try:
            await page.close()
        except Exception:
            pass
    if not picked:
        print("no suitable fresh thread found")
        return
    thread_id, title, permalink, ncomments = picked
    print(f"thread: {title} ({ncomments} comments) -> {permalink}")

    topic = title
    extra = f"You are replying in a Reddit thread titled '{title}'. Sound natural, UK casual."
    results = []
    for i, (username, profile) in enumerate(PROFILES.items()):
        if i:
            await asyncio.sleep(180 + random.randint(0, 120))
        result = await bot_comment(username, profile, thread_id, title, topic, extra, bots=bots)
        bot = next((b for b in bots if b.profile_uuid == profile), bots[0])
        farm.log_action(farm.bot_label(bot), bot.persona.name, "reddit_comment",
                        f"r/CasualUK/{thread_id}", "ok" if result["ok"] else "fail",
                        result.get("text", "")[:80] or str(result.get("body", "")))
        print(username, "->", "OK" if result["ok"] else "FAIL", "|", result.get("text", result.get("body", ""))[:80])
        results.append(result)

    print(json.dumps({"thread": permalink, "results": results}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
