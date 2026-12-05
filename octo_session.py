from __future__ import annotations

import asyncio
import random
from types import TracebackType

from octo_client import OctoLocalClient, OctoError, ProfileNotFound
from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright

BASE_DEBUG_PORT = 9222


class OctoSession:
    def __init__(self, uuid: str, *, debug_port: int | None = None,
                 keep_running: bool = True, cdp_host: str = "127.0.0.1") -> None:
        self.uuid = uuid
        self.requested_port = debug_port
        self.keep_running = keep_running
        self.cdp_host = cdp_host
        self.client = OctoLocalClient()
        self.debug_port: int | None = None
        self.ws_endpoint: str | None = None
        self.profile_info: dict = {}
        self._pw: Playwright | None = None
        self.browser: Browser | None = None
        self.reused = False
        self._port_lock = asyncio.Lock()

    async def _allocate_port(self) -> int:
        async with self._port_lock:
            used = await asyncio.to_thread(self.client.active_ports)
            used.update(_inprocess_ports)
            port = self.requested_port or BASE_DEBUG_PORT
            while port in used:
                port += 1
            _inprocess_ports.add(port)
            return port

    async def _release_port(self, port: int | None) -> None:
        if port is not None:
            _inprocess_ports.discard(port)

    async def _ensure_running(self) -> dict:
        info = await asyncio.to_thread(self.client.get_active, self.uuid)
        if info:
            self.reused = True
            raw_port = info.get("debug_port")
            ws = info.get("ws_endpoint")
            if raw_port or ws:
                self.profile_info = info
                self.debug_port = int(raw_port) if raw_port else None
                self.ws_endpoint = ws
                return info
            # running but without a debug port; restart with one
            await asyncio.to_thread(self.client.stop_profile, self.uuid)
            await asyncio.sleep(2.0)
        port = await self._allocate_port()
        try:
            info = await asyncio.to_thread(self.client.start_profile, self.uuid, port)
        except OctoError:
            await self._release_port(port)
            raise
        except Exception:
            await self._release_port(port)
            raise
        if isinstance(info, dict) and info.get("code") == "profiles.already_started":
            info = await asyncio.to_thread(self.client.get_active, self.uuid) or info
        self.profile_info = info
        raw_port = info.get("debug_port", port)
        self.debug_port = int(raw_port) if raw_port else port
        self.ws_endpoint = info.get("ws_endpoint")
        return info

    async def __aenter__(self) -> "OctoSession":
        try:
            await self._ensure_running()
        except ProfileNotFound as exc:
            raise ProfileNotFound(f"Octo profile {self.uuid} not found: {exc}") from exc
        self._pw = await async_playwright().start()
        cdp_url = f"http://{self.cdp_host}:{self.debug_port}" if self.debug_port else None
        try:
            assert self._pw is not None
            if cdp_url:
                self.browser = await self._pw.chromium.connect_over_cdp(cdp_url, timeout=30000)
            elif self.ws_endpoint:
                self.browser = await self._pw.chromium.connect_over_cdp(self.ws_endpoint, timeout=30000)
            else:
                raise OctoError(f"profile {self.uuid} has no debug port or ws_endpoint")
        except Exception:
            await self._shutdown_pw()
            raise
        return self

    @property
    def context(self) -> BrowserContext:
        if self.browser is None or not self.browser.contexts:
            raise OctoError(f"no browser context available for profile {self.uuid}")
        return self.browser.contexts[0]

    async def new_page(self) -> Page:
        return await self.context.new_page()

    async def new_context(self, **kwargs) -> BrowserContext:
        if self.browser is None:
            raise OctoError(f"no browser attached for profile {self.uuid}")
        return await self.browser.new_context(**kwargs)

    async def _shutdown_pw(self) -> None:
        if self.browser:
            try:
                await self.browser.close()
            except Exception:
                pass
            self.browser = None
        if self._pw:
            try:
                await self._pw.stop()
            except Exception:
                pass
            self._pw = None

    async def __aexit__(self, exc_type: type[BaseException] | None,
                       exc: BaseException | None,
                       tb: TracebackType | None) -> None:
        await self._shutdown_pw()
        await self._release_port(self.requested_port)
        if not self.keep_running:
            try:
                await asyncio.to_thread(self.client.stop_profile, self.uuid)
            except OctoError:
                pass


_inprocess_ports: set[int] = set()


async def pick_random_delay(rng: random.Random | None = None,
                            low: float = 0.3, high: float = 1.5) -> float:
    return (rng or random).uniform(low, high)
