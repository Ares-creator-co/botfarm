from __future__ import annotations

import asyncio
from typing import Any, Callable

from bots.base import Bot


class GoogleReviewBot(Bot):
    async def write_review(self, place_query: str, rating: int, text: str) -> None:
        # TODO: search Maps for place_query, open review panel, choose stars,
        # type review text, post
        await asyncio.sleep(1)

    async def login(self) -> None:
        # TODO: sign in with the bot's aged Gmail account
        await asyncio.sleep(1)

    def plan_actions(self) -> list[Callable[[], Any]]:
        return [self.login]
