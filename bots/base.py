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
                         **kwargs: Any) -> None:
        el = await page.query_selector(selector)
        if el is None:
            raise RuntimeError(f"no element for selector {selector}")
        await self.type_into(page, el, text, **kwargs)

    async def _mouse_to(self, page: Page, element: ElementHandle) -> None:
        """Move the mouse to an element along a slightly curved path."""
        try:
            box = await element.bounding_box()
        except Exception:
            box = None
        if not box:
            return
        tx = box["x"] + box["width"] * self.rng.uniform(0.3, 0.7)
        ty = box["y"] + box["height"] * self.rng.uniform(0.3, 0.7)
        cx, cy = tx + self.rng.uniform(-60, 60), ty + self.rng.uniform(-60, 60)
        steps = self.rng.randint(6, 12)
        for i in range(1, steps + 1):
            t = i / steps
            # quadratic curve bending toward a random control point
            ax = (1 - t) ** 2 * (cx + self.rng.uniform(-40, 40)) + (1 - t) * t * 2 * cx + t * t * tx
            ay = (1 - t) ** 2 * (cy + self.rng.uniform(-40, 40)) + (1 - t) * t * 2 * cy + t * t * ty
            try:
                await page.mouse.move(ax, ay)
            except Exception:
                return
            await asyncio.sleep(self.rng.uniform(0.005, 0.03))

    async def type_into(self, page: Page, element: ElementHandle, text: str,
                        *, min_delay_ms: int = 60, max_delay_ms: int = 220) -> None:
        await self._mouse_to(page, element)
        await element.click()
        await asyncio.sleep(self.rng.uniform(0.1, 0.4))
        i = 0
        while i < len(text):
            # burst: 2-5 chars typed fast
            burst = min(self.rng.randint(2, 5), len(text) - i)
            for _ in range(burst):
                ch = text[i]
                await page.keyboard.type(ch, delay=self.rng.randint(30, 90))
                i += 1
            # pause between bursts, with occasional hesitation
            roll = self.rng.random()
            if roll < 0.06:
                await asyncio.sleep(self.rng.uniform(2.0, 4.0))
            elif roll < 0.45:
                await asyncio.sleep(self.rng.uniform(0.1, 1.2))
            else:
                await asyncio.sleep(self.rng.uniform(0.05, 0.35))
            # typo + backspace fix (~1% of characters)
            if self.rng.random() < 0.01 and i < len(text):
                near = "abcdefghijklmnopqrstuvwxyz"
                wrong = self.rng.choice(near)
                await page.keyboard.type(wrong, delay=self.rng.randint(30, 90))
                await asyncio.sleep(self.rng.uniform(0.15, 0.5))
                await page.keyboard.press("Backspace")
                i += 1

    async def human_click(self, page: Page, selector: str) -> None:
        await asyncio.sleep(self.rng.uniform(0.3, 1.5))
        el = await page.query_selector(selector)
        if el is None:
            raise RuntimeError(f"no element for selector {selector}")
        await self._mouse_to(page, el)
        await el.click(timeout=10000)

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
