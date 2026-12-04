from __future__ import annotations

import random
import time
from typing import Any

import requests

from config import settings


class OctoAPIError(Exception):
    pass


class OctoTokenInvalid(OctoAPIError):
    pass


class OctoRateLimited(OctoAPIError):
    pass


class OctoClient:
    def __init__(self, api_token: str | None = None, base_url: str | None = None) -> None:
        self.api_token = api_token or settings.octo_api_token
        self.base_url = (base_url or settings.octo_base_url).rstrip("/")
        self.local_url = settings.octo_local_url.rstrip("/")
        self._session = requests.Session()
        self._session.headers["X-Octo-Api-Token"] = self.api_token
        self._last_request_ts = 0.0
        self._min_interval = 60.0 / settings.octo_rate_limit_rpm

    def _request(self, method: str, path: str, json: dict[str, Any] | None = None,
                 params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.api_token:
            raise OctoTokenInvalid("OCTO_API_TOKEN is not set")
        self._throttle()
        url = f"{self.base_url}{path}"
        backoff = 2.0
        for attempt in range(5):
            resp = self._session.request(method, url, json=json, params=params, timeout=30)
            if resp.status_code == 429:
                time.sleep(backoff)
                backoff *= 2
                continue
            data = resp.json() if resp.content else {}
            success = data.get("success", resp.ok)
            if success:
                return data.get("data", data)
            code = str(data.get("code", ""))
            message = str(data.get("message", ""))
            if "token" in message.lower() or code in ("unauthorized", "invalid_token"):
                raise OctoTokenInvalid(f"Octo API token invalid: {message or code}")
            if resp.status_code >= 500:
                time.sleep(backoff)
                backoff *= 2
                continue
            raise OctoAPIError(f"Octo API error {resp.status_code}: {message or data}")
        raise OctoRateLimited(f"Octo API still rate-limited after retries: {path}")

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_request_ts = time.monotonic()

    def list_profiles(self, page: int = 1, page_size: int = 50) -> list[dict[str, Any]]:
        data = self._request("GET", "/profiles/list", params={"page": page, "page_size": page_size})
        items = data.get("profiles", data) if isinstance(data, dict) else data
        return items if isinstance(items, list) else []

    def create_profile(self, name: str, proxy: dict[str, Any] | None = None,
                       tags: list[str] | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {"name": name}
        if proxy:
            body["proxy"] = {"type": "http", "host": proxy["host"], "port": proxy["port"],
                             "login": proxy["user"], "password": proxy["password"]}
        if tags:
            body["tags"] = tags
        return self._request("POST", "/profiles", json=body)

    def delete_profile(self, uuid: str) -> dict[str, Any]:
        return self._request("DELETE", f"/profiles/{uuid}")

    def update_profile_proxy(self, uuid: str, proxy: dict[str, Any]) -> dict[str, Any]:
        body = {"proxy": {"type": "http", "host": proxy["host"], "port": proxy["port"],
                          "login": proxy["user"], "password": proxy["password"]}}
        return self._request("PATCH", f"/profiles/{uuid}", json=body)

    def start_profile(self, uuid: str) -> dict[str, Any]:
        return self._request("POST", f"/profiles/{uuid}/connect")

    def stop_profile(self, uuid: str) -> dict[str, Any]:
        return self._request("POST", f"/profiles/{uuid}/disconnect")

    def get_cdp_port(self, uuid: str) -> int | None:
        data = self._request("GET", f"/profiles/{uuid}/connect")
        return data.get("debug_port") if isinstance(data, dict) else None


def local_cdp_list() -> dict[str, Any]:
    try:
        resp = requests.get(f"{settings.octo_local_url}/json/list", timeout=5)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as exc:
        return {"error": str(exc)}


def assign_proxies_round_robin(profile_count: int, proxies: list[dict[str, str]]) -> list[dict[str, str]]:
    if not proxies:
        return []
    return [proxies[i % len(proxies)] for i in range(profile_count)]


if __name__ == "__main__":
    client = OctoClient()
    try:
        profiles = client.list_profiles()
        print(f"{len(profiles)} profiles")
    except OctoAPIError as exc:
        print(f"octo error: {exc}")
    print(random.choice(["dry-run", "ok"]))
