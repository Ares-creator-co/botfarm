"""Fetch static residential (ISP) proxies from the Byteful API into data/proxies.txt.

Env vars:
  BYTEFUL_PUBLIC_KEY   - public API key (X-API-Public-Key)
  BYTEFUL_PROXY_KEY    - private API key (X-API-Private-Key)

API: GET https://api.byteful.com/1.0/public/user/proxy/search
Headers: X-API-Public-Key, X-API-Private-Key
Each item's http_formatted field is already host:port:user:pass.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

API_URL = "https://api.byteful.com/1.0/public/user/proxy/search"
OUTPUT = BASE_DIR / "data" / "proxies.txt"


def fetch_proxies(country: str = "gb", proxy_type: str = "isp") -> list[dict]:
    headers = {
        "X-API-Public-Key": os.environ.get("BYTEFUL_PUBLIC_KEY", ""),
        "X-API-Private-Key": os.environ.get("BYTEFUL_PROXY_KEY", ""),
    }
    results: list[dict] = []
    page = 1
    while True:
        resp = requests.get(
            API_URL,
            headers=headers,
            params={"proxy_type": proxy_type, "country_id": country, "page": page},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json().get("data", [])
        if not data:
            break
        results.extend(data)
        if len(data) < 100:
            break
        page += 1
    return results


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
    proxies = fetch_proxies()
    lines: list[str] = []
    seen: set[str] = set()
    for p in proxies:
        line = p.get("http_formatted")
        if line and line not in seen:
            seen.add(line)
            lines.append(line)
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text("\n".join(lines) + ("\n" if lines else ""))
    print(f"wrote {len(lines)} proxies to {OUTPUT}")


if __name__ == "__main__":
    main()
