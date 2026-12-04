from __future__ import annotations

import itertools
import random
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import requests

from config import settings


@dataclass
class Proxy:
    host: str
    port: int
    user: str
    password: str

    def as_url(self, scheme: str = "http") -> str:
        return f"{scheme}://{self.user}:{self.password}@{self.host}:{self.port}"

    def as_dict(self) -> dict[str, str]:
        return {"host": self.host, "port": self.port, "user": self.user, "password": self.password}


def parse_proxy_line(line: str) -> Proxy | None:
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    parts = line.replace("http://", "").split(":")
    if len(parts) != 4:
        return None
    host, port, user, password = parts
    return Proxy(host=host, port=int(port), user=user, password=password)


def load_proxies(path: Path | None = None) -> list[Proxy]:
    path = path or settings.proxy_file
    if not path.exists():
        return []
    proxies: list[Proxy] = []
    for line in path.read_text().splitlines():
        proxy = parse_proxy_line(line)
        if proxy:
            proxies.append(proxy)
    return proxies


class ProxyPool:
    def __init__(self, proxies: list[Proxy] | None = None) -> None:
        self.proxies = proxies if proxies is not None else load_proxies()
        self._cycle = itertools.cycle(self.proxies) if self.proxies else None

    def __len__(self) -> int:
        return len(self.proxies)

    def next(self) -> Proxy | None:
        return next(self._cycle) if self._cycle else None

    def assign(self, n: int) -> list[Proxy | None]:
        return [self.next() for _ in range(n)]

    def to_dicts(self) -> list[dict[str, str]]:
        return [p.as_dict() for p in self.proxies]


def health_check(proxy: Proxy, timeout: float = 15.0) -> dict[str, object]:
    try:
        resp = requests.get("https://api.ipify.org?format=json",
                            proxies={"http": proxy.as_url(), "https": proxy.as_url()},
                            timeout=timeout)
        resp.raise_for_status()
        return {"ok": True, "ip": resp.json().get("ip")}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def check_all(proxies: list[Proxy] | None = None) -> list[dict[str, object]]:
    proxies = proxies if proxies is not None else load_proxies()
    return [{"host": p.host, "port": p.port, **health_check(p)} for p in proxies]


def random_exit_hint(proxy: Proxy, rng: random.Random | None = None) -> str:
    rng = rng or random.Random()
    parsed = urlparse(proxy.as_url())
    return f"{parsed.hostname}:{parsed.port}#{rng.randint(1, 999)}"
