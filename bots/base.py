from __future__ import annotations

import asyncio
import random
import re
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Awaitable, Callable

from octo_session import OctoSession
from personas import Persona
from playwright.async_api import ElementHandle, Page


class NeedsLogin(Exception):
    pass


ActionFn = Callable[[Page], Awaitable[Any]]


class BaseBot:
    def __init__(self, persona: Persona, profile_uuid: str,
                 username: str | None = None, password: str | None = None) -> None:
        self.persona = persona
        self.profile_uuid = profile_uuid
        self.username = username
        self.password = password
        self.rng = random.Random()
        self.keep_running = True

    @asynccontextmanager
    async def session(self, *, keep_running: bool | None = None) -> AsyncIterator[OctoSession]:
        ses = OctoSession(self.profile_uuid,
                          keep_running=self.keep_running if keep_running is None else keep_running)
        async with ses as s:
            yield s

    @asynccontextmanager
    async def page(self, *, keep_running: bool | None = None) -> AsyncIterator[Page]:
        async with self.session(keep_running=keep_running) as ses:
            p = await ses.new_page()
            try:
                yield p
            finally:
                try:
                    await p.close()
                except Exception:
                    pass

    async def run_task(self, action: ActionFn, *, keep_running: bool | None = None) -> Any:
        async with self.page(keep_running=keep_running) as p:
            return await action(p)

    async def human_type(self, page: Page, selector: str, text: str,
                         *, min_delay_ms: int = 60, max_delay_ms: int = 220) -> None:
        await page.click(selector)
        for ch in text:
            await page.keyboard.type(ch, delay=self.rng.randint(min_delay_ms, max_delay_ms))
            if self.rng.random() < 0.08:
                await asyncio.sleep(self.rng.uniform(0.2, 0.6))

    async def type_into(self, page: Page, element: ElementHandle, text: str,
                        *, min_delay_ms: int = 60, max_delay_ms: int = 220) -> None:
        await element.click()
        for ch in text:
            await page.keyboard.type(ch, delay=self.rng.randint(min_delay_ms, max_delay_ms))
            if self.rng.random() < 0.08:
                await asyncio.sleep(self.rng.uniform(0.2, 0.6))

    async def human_click(self, page: Page, selector: str) -> None:
        await asyncio.sleep(self.rng.uniform(0.3, 1.5))
        await page.click(selector, timeout=10000)

    async def random_scroll(self, page: Page, *, times: int | None = None) -> None:
        n = times or self.rng.randint(1, 4)
        for _ in range(n):
            delta = self.rng.randint(300, 1200)
            await page.mouse.wheel(0, delta)
            await asyncio.sleep(self.rng.uniform(0.4, 1.2))

    async def human_pause(self, low: float = 0.3, high: float = 1.5) -> None:
        await asyncio.sleep(self.rng.uniform(low, high))

    async def human_pause_long(self, low: float = 2.0, high: float = 6.0) -> None:
        await asyncio.sleep(self.rng.uniform(low, high))

    async def maybe_stumble(self, page: Page, chance: float = 0.3) -> None:
        if self.rng.random() < chance:
            await self.random_scroll(page, times=1)
            await self.human_pause()
