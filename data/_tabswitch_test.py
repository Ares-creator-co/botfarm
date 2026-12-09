import asyncio
import json
import sys
import threading
import time

import requests

sys.path.insert(0, r"C:\botfarm")

UUID = "4efa3b5fd67d4fa3a3386e71331bebad"

events = []


def consume():
    try:
        with requests.get(f"http://localhost:8000/api/stream/{UUID}", stream=True,
                          timeout=(10, 60)) as r:
            for line in r.iter_lines(decode_unicode=True):
                if line and line.startswith("data: "):
                    d = json.loads(line[6:])
                    events.append((time.time(), d["state"], len(d["b64"] or ""), d["url"][:60]))
    except Exception as e:
        events.append((time.time(), "SSE-ERR", 0, str(e)[:60]))


async def switch_tabs():
    from octo_session import OctoSession
    await asyncio.sleep(8)
    async with OctoSession(UUID) as s:
        page = await s.new_page()
        await page.goto("https://example.com/", wait_until="domcontentloaded", timeout=60000)
        await page.bring_to_front()
        await asyncio.sleep(6)
        await page.close()
    await asyncio.sleep(6)


t = threading.Thread(target=consume, daemon=True)
t.start()
t0 = time.time()
asyncio.run(switch_tabs())
for ts, state, blen, url in events:
    print(f"{ts-t0:6.1f}s {state:10s} len={blen:6d} {url}")
print("total events:", len(events))
