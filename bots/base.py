from __future__ import annotations

import abc
import asyncio
import random
from dataclasses import dataclass, field
from typing import Any

from personas import Persona
from proxies import Proxy

PLAYWRIGHT_CONNECTED = False
try:
    from playwright.async_api import Browser, BrowserContext, async_playwright
    PLAYWRIGHT_CONNECTED = True
except ImportError:
    async_playwright = None
    Browser = None
    BrowserContext = None


@dataclass
class Bot:
    persona: Persona
    profile_uuid: str
    proxy: Proxy | None = None
    cdp_port: int | None = None
    rng: random.Random = field(default_factory=lambda: random.Random())
    context: Any = None

    async def launch(self) -> None:
        if not PLAYWRIGHT_CONNECTED:
            return
        async with async_playwright() as pw:
            if self.cdp_port:
                browser: Browser = await pw.chromium.connect_over_cdp(f"http://localhost:{self.cdp_port}")
            else:
                browser = await pw.chromium.launch(headless=True)
            proxy_cfg = {"server": self.proxy.as_url()} if self.proxy else None
            self.context = await browser.new_context(proxy=proxy_cfg)
            await self.run_session()

    async def run_session(self) -> None:
        for action in self.plan_actions():
            await action()
            await asyncio.sleep(self.humanized_delay())

    def humanized_delay(self, base: tuple[int, int] = (5, 45)) -> float:
        return self.rng.uniform(*base)

    @abc.abstractmethod
    def plan_actions(self) -> list[Any]:
        ...

    async def shutdown(self) -> None:
        if self.context:
            await self.context.close()
            self.context = None
