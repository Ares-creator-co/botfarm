from __future__ import annotations

import asyncio
from typing import Any, Callable

from bots.base import Bot


class TrustpilotBot(Bot):
    async def write_review(self, domain: str, rating: int, text: str) -> None:
        # TODO: find company page on Trustpilot, click "Write a review",
        # select rating (1-5), type review text, submit
        await asyncio.sleep(1)

    async def login(self) -> None:
        # TODO: log in with the aged Gmail-linked account
        await asyncio.sleep(1)

    def plan_actions(self) -> list[Callable[[], Any]]:
        return [self.login]
