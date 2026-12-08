from __future__ import annotations

from typing import Any

import requests

from config import settings


class OctoError(Exception):
    pass


class ProfileNotFound(OctoError):
    pass


class OctoAPIError(OctoError):
    pass


class OctoTokenInvalid(OctoError):
    pass


class OctoRateLimited(OctoError):
    pass


class OctoLocalClient:
    def __init__(self, base_url: str | None = None, timeout: float = 30.0) -> None:
        self.base_url = (base_url or settings.octo_local_url).rstrip("/")
        self.timeout = timeout

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def _request(self, method: str, path: str, json: dict[str, Any] | None = None) -> Any:
        import time

        last: Exception | None = None
        for attempt in range(6):
            try:
                resp = requests.request(method, self._url(path), json=json,
                                        timeout=self.timeout)
                break
            except requests.RequestException as exc:
                last = exc
                time.sleep(3 + attempt * 5)
        else:
            raise OctoAPIError(
                f"local Octo API unreachable at {self.base_url}: {last}") from last

        if resp.status_code == 404:
            raise ProfileNotFound(f"local API 404 for {path}")
        data: Any
        try:
            data = resp.json() if resp.content else {}
        except ValueError as exc:
            raise OctoAPIError(f"local API returned non-JSON: {resp.text[:200]}") from exc
        if resp.status_code >= 400:
            raise OctoAPIError(f"local API {resp.status_code} for {path}: {data}")
        return data

    def active_profiles(self) -> list[dict[str, Any]]:
        data = self._request("GET", "/api/profiles/active")
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("profiles"), list):
            return data["profiles"]
        return []

    def get_active(self, uuid: str) -> dict[str, Any] | None:
        for p in self.active_profiles():
            if p.get("uuid") == uuid:
                return p
        return None

    def start_profile(self, uuid: str, debug_port: int | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {"uuid": uuid}
        if debug_port is not None:
            body["debug_port"] = debug_port
        return self._request("POST", "/api/profiles/start", json=body)

    def stop_profile(self, uuid: str) -> dict[str, Any]:
        return self._request("POST", "/api/profiles/stop", json={"uuid": uuid})

    def active_ports(self) -> set[int]:
        ports: set[int] = set()
        for p in self.active_profiles():
            raw = p.get("debug_port")
            if raw:
                try:
                    ports.add(int(raw))
                except (TypeError, ValueError):
                    continue
        return ports


class OctoCloudClient:
    def __init__(self, api_token: str | None = None, base_url: str | None = None) -> None:
        self.api_token = api_token or settings.octo_api_token
        self.base_url = (base_url or settings.octo_base_url).rstrip("/")
        self._session = requests.Session()
        self._session.headers["X-Octo-Api-Token"] = self.api_token

    def _request(self, method: str, path: str, json: dict[str, Any] | None = None,
                 params: dict[str, Any] | None = None) -> Any:
        resp = self._session.request(method, f"{self.base_url}{path}", json=json,
                                     params=params, timeout=30)
        try:
            data = resp.json()
        except ValueError as exc:
            raise OctoAPIError(f"cloud API non-JSON response {resp.status_code}") from exc
        if data.get("success") is False:
            code = str(data.get("code", ""))
            if code == "api_token" or "token" in code:
                raise OctoTokenInvalid(
                    "Octo cloud API token invalid (code=api_token). "
                    "Set a valid OCTO_API_TOKEN in .env, or use the local API "
                    "(OctoLocalClient) which requires no token."
                )
            raise OctoAPIError(f"cloud API error: {data}")
        return data.get("data", data)

    def list_profiles(self, page: int = 1, page_size: int = 50) -> list[dict[str, Any]]:
        data = self._request("GET", "/profiles/list", params={"page": page, "page_size": page_size})
        items = data.get("profiles", data) if isinstance(data, dict) else data
        return items if isinstance(items, list) else []

    def check_token(self) -> bool:
        try:
            self.list_profiles(page_size=1)
            return True
        except OctoError:
            return False
