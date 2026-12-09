"""Harvest real public Trustpilot UK reviews via headed Playwright (AWS WAF),
parsing reviews out of __NEXT_DATA__ JSON."""
import asyncio
import json
import random
import re
from pathlib import Path

from playwright.async_api import async_playwright

OUT = Path(r"C:\botfarm\training\raw\trustpilot_raw.jsonl")

DOMAINS = [
    "www.argos.co.uk", "www.currys.co.uk", "www.screwfix.com",
    "www.toolstation.com", "www.halfords.com", "www.wilko.com",
    "www.dpd.co.uk", "www.evri.com", "www.matalan.co.uk",
    "www.mandmdirect.com", "www.sportsdirect.com", "www.homebase.co.uk",
    "www.wickes.co.uk", "www.scs.co.uk", "www.aos.com",
]

rng = random.Random(7)


def unescape(s: str) -> str:
    return (s.replace("&amp;", "&").replace("&#x27;", "'").replace("&#39;", "'")
             .replace("&quot;", '"').replace("&nbsp;", " ").strip())


def parse_next(html: str) -> list[dict]:
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
                  html, re.S)
    if not m:
        return []
    try:
        d = json.loads(m.group(1))
        return d["props"]["pageProps"].get("reviews") or []
    except Exception:
        return []


async def harvest():
    seen: set[str] = set()
    total = 0
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=False, args=["--window-position=2400,1200", "--window-size=1400,1000"])
        page = await browser.new_page()
        for dom in DOMAINS:
            if total >= 650:
                break
            for pg in range(1, 5):
                url = f"https://uk.trustpilot.com/review/{dom}?page={pg}"
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=90000)
                except Exception as e:
                    print(f"! goto {url}: {e}")
                    break
                rvs = []
                for _ in range(12):
                    await page.wait_for_timeout(2500)
                    rvs = parse_next(await page.content())
                    if rvs:
                        break
                n = 0
                rows = []
                for r in rvs:
                    text = unescape(r.get("text") or "")
                    rating = r.get("rating")
                    lang = r.get("language")
                    if isinstance(lang, dict):
                        lang = lang.get("code")
                    if not (35 <= len(text) <= 600) or rating is None:
                        continue
                    if lang and lang not in ("en", "en-GB"):
                        continue
                    key = text.lower()[:80]
                    if key in seen:
                        continue
                    seen.add(key)
                    rows.append({"domain": dom, "rating": rating, "text": text})
                    n += 1
                total += n
                print(f"{dom} p{pg}: +{n} (total {total})", flush=True)
                if rows:
                    with open(OUT, "a", encoding="utf-8") as f:
                        for r in rows:
                            f.write(json.dumps(r, ensure_ascii=False) + "\n")
                await page.wait_for_timeout(rng.randint(2000, 4500))
        await browser.close()
    print(f"DONE {total}", flush=True)


asyncio.run(harvest())
