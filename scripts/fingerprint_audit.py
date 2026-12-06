"""Fingerprint audit: run each Octo profile through bot.sannysoft.com and
amiunique.org, extract failing indicators, print a PASS/FAIL table and save
data/fingerprint_audit.json."""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from farm import load_profile_registry  # noqa: E402
from octo_session import OctoSession  # noqa: E402

SANNYSOFT = "https://bot.sannysoft.com/"
OUT = Path(__file__).resolve().parent.parent / "data" / "fingerprint_audit.json"

# row name -> "fail if" predicate over the row's value cell
FAIL_IF = {
    "webdriver": lambda v: v.lower() == "true",
    "chrome runtime": lambda v: "missing" in v.lower() or not v.strip(),
    "plugins": lambda v: "0" == v.strip(),
    "languages": lambda v: not v.strip(),
    "webgl vendor": lambda v: "swiftshader" in v.lower() or "missing" in v.lower(),
    "hardware concurrency": lambda v: v.strip().isdigit() and int(v) <= 2,
    "device memory": lambda v: v.strip().isdigit() and int(v) <= 2,
}


async def _amiunique(page) -> None:
    await page.goto("https://amiunique.org/fp", wait_until="domcontentloaded", timeout=25000)
    await asyncio.sleep(5)
    js = await page.evaluate("""() => {
        const grab = () => document.body ? document.body.innerText : '';
        return {text: grab().slice(0, 4000)};
    }""")
    text = js.get("text", "").lower()
    _AMIUNIQUE["data"] = {
        "swiftshader": "swiftshader" in text,
        "headless_hint": "headless" in text,
        "sniffed": text[:400],
    }


_AMIUNIQUE: dict = {}


async def audit_profile(uuid: str) -> dict:
    result: dict = {"uuid": uuid, "checks": {}, "amiunique": {}, "error": None}
    async with OctoSession(uuid, keep_running=True) as ses:
        page = await ses.new_page()
        try:
            await page.goto(SANNYSOFT, wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(4)
            rows = await page.eval_on_selector_all(
                "table tr",
                """rows => rows.map(r => {
                     const cells = [...r.querySelectorAll('td')];
                     return cells.length >= 2
                       ? [cells[0].innerText.trim(), cells[1].innerText.trim()]
                       : null;
                   }).filter(Boolean)""")
            for name, value in rows:
                name = " ".join(name.split())
                value = " ".join(value.split())
                key = name.lower()
                for pattern, fail in FAIL_IF.items():
                    if pattern in key:
                        result["checks"][name] = {"value": value, "pass": not fail(value)}
            _AMIUNIQUE.clear()
            # amiunique: grab a few headline attributes (best-effort, short timeout)
            try:
                await asyncio.wait_for(_amiunique(page), timeout=30)
            except Exception as exc:
                pass
            result["amiunique"] = _AMIUNIQUE.get("data", result["amiunique"])
        except Exception as exc:
            result["error"] = f"{type(exc).__name__}: {exc}"[:200]
        finally:
            try:
                await page.close()
            except Exception:
                pass
    return result


def judge(result: dict) -> tuple[str, list[str]]:
    if result.get("error"):
        return "ERR", [result["error"]]
    fails = [name for name, c in result["checks"].items() if not c["pass"]]
    return ("FAIL" if fails else "PASS"), fails


async def main() -> None:
    parser = argparse.ArgumentParser(description="fingerprint audit over Octo profiles")
    parser.add_argument("--uuid", action="append", help="profile uuid(s); default all")
    args = parser.parse_args()

    profiles = load_profile_registry()
    uuids = args.uuid or [p.uuid for p in profiles]
    if not uuids:
        print("no profiles registered (data/profiles.json)")
        return

    results = []
    for uuid in uuids:
        print(f"auditing {uuid[:12]} ...", flush=True)
        results.append(await audit_profile(uuid))

    print(f"\n{'PROFILE':<16} {'RESULT':<6} FAILING INDICATORS")
    print("-" * 70)
    for r in results:
        verdict, fails = judge(r)
        label = r["uuid"][:14]
        print(f"{label:<16} {verdict:<6} {'; '.join(fails) if fails else '-'}")
        for name, c in r["checks"].items():
            print(f"    {name:<28} {str(c['value'])[:30]:<32} {'ok' if c['pass'] else 'FAIL'}")

    OUT.write_text(json.dumps(results, indent=2))
    print(f"\nsaved -> {OUT}")


if __name__ == "__main__":
    asyncio.run(main())
