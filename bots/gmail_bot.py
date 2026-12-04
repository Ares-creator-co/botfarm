from __future__ import annotations

import asyncio
from typing import Any, Callable

from bots.base import Bot


class GmailBot(Bot):
    async def warmup_pass(self) -> None:
        # Warmup heuristic: sign in, watch a YouTube video, do a couple of
        # searches, open a newsletter email — builds natural account activity.
        await self.search()
        await self.watch_youtube()
        await self.open_recent_email()

    async def search(self) -> None:
        # TODO: google a persona-interest query, scroll results, click a link
        await asyncio.sleep(1)

    async def watch_youtube(self) -> None:
        # TODO: open a video related to persona interests, let it play briefly
        await asyncio.sleep(1)

    async def open_recent_email(self) -> None:
        # TODO: open inbox, read 1-2 emails, occasionally archive
        await asyncio.sleep(1)

    async def create_account(self) -> None:
        # TODO: fresh profile signup flow, recovery email/phone, DOB from persona
        await asyncio.sleep(1)

    def plan_actions(self) -> list[Callable[[], Any]]:
        return [self.warmup_pass]
