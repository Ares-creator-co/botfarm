"""Shared browser concurrency gate.

One place limits how many Octo profiles run at once (global slot count) and
guarantees each profile uuid is used by at most one task at a time.

Priority: campaign tasks (0) > warmup tasks (1) > idle/status tasks (2).
When a slot frees up, the highest-priority waiter (FIFO within a priority)
gets it first.
"""
from __future__ import annotations

import asyncio
import itertools
import logging
from typing import Any

from config import settings

log = logging.getLogger("scheduler")

PRIORITY_CAMPAIGN = 0
PRIORITY_WARMUP = 1
PRIORITY_IDLE = 2


class GateTimeout(Exception):
    pass


class BrowserGate:
    def __init__(self, max_concurrent: int | None = None) -> None:
        self.max_concurrent = max_concurrent or settings.max_concurrent_browsers
        self._slots = self.max_concurrent
        self._busy: set[str] = set()
        self._waiters: list[tuple[int, int, str, asyncio.Future]] = []
        self._seq = itertools.count()

    def stats(self) -> dict[str, Any]:
        return {"active": self.max_concurrent - self._slots,
                "max": self.max_concurrent,
                "busy_uuids": sorted(self._busy),
                "waiting": len(self._waiters)}

    def is_busy(self, uuid: str) -> bool:
        return uuid in self._busy

    def _try_acquire(self, uuid: str) -> bool:
        if uuid in self._busy or self._slots <= 0:
            return False
        self._busy.add(uuid)
        self._slots -= 1
        return True

    def _sorted_waiters(self) -> list[tuple[int, int, str, asyncio.Future]]:
        return sorted(self._waiters, key=lambda w: (w[0], w[1]))

    def _dispatch(self) -> None:
        """Grant slots to queued waiters, highest priority first."""
        if self._slots <= 0:
            return
        deferred: list[tuple[int, int, str, asyncio.Future]] = []
        for entry in self._sorted_waiters():
            if self._slots <= 0:
                break
            _, _, uuid, fut = entry
            if fut.done():
                continue
            if uuid in self._busy:
                deferred.append(entry)  # same uuid already running elsewhere
                continue
            self._waiters.remove(entry)
            self._busy.add(uuid)
            self._slots -= 1
            fut.set_result(None)
        self._waiters.extend(deferred)

    async def acquire(self, uuid: str, *, priority: int = PRIORITY_IDLE,
                      timeout: float | None = None) -> None:
        """Block until a global slot is free AND this uuid is not in use."""
        if self._try_acquire(uuid):
            return
        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        entry = (priority, next(self._seq), uuid, fut)
        self._waiters.append(entry)
        try:
            await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            if fut.done() and not fut.cancelled():
                self.release(uuid)  # granted concurrently; give slot back
                return
            try:
                self._waiters.remove(entry)
            except ValueError:
                pass
            raise GateTimeout(f"gate timeout for {uuid[:8]} after {timeout}s") from None

    def release(self, uuid: str) -> None:
        if uuid not in self._busy:
            return
        self._busy.discard(uuid)
        self._slots += 1
        self._dispatch()

    async def run(self, uuid: str, coro: Any, *, priority: int = PRIORITY_IDLE,
                  timeout: float | None = None) -> Any:
        await self.acquire(uuid, priority=priority, timeout=timeout)
        try:
            return await coro
        finally:
            self.release(uuid)


gate = BrowserGate()
