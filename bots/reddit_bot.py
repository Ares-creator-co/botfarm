from __future__ import annotations

import asyncio
from typing import Any, Callable

from bots.base import Bot
from personas import Persona
from proxies import Proxy


class RedditBot(Bot):
    def __init__(self, persona: Persona, profile_uuid: str,
                 username: str | None = None, password: str | None = None,
                 proxy: Proxy | None = None) -> None:
        super().__init__(persona=persona, profile_uuid=profile_uuid, proxy=proxy)
        self.username = username
        self.password = password

    async def ensure_logged_in(self) -> None:
        page = await self.context.new_page()
        await page.goto("https://www.reddit.com/login")
        # TODO: enter aged credentials, handle 2FA / captcha via profile session reuse
        await asyncio.sleep(1)

    async def create_post(self, subreddit: str, title: str, body: str) -> None:
        # TODO: navigate to submit page, fill title/body, submit with human typing delays
        await asyncio.sleep(1)

    async def comment(self, permalink: str, text: str) -> None:
        # TODO: open permalink, type comment, submit
        await asyncio.sleep(1)

    async def reply(self, comment_permalink: str, text: str) -> None:
        # TODO: expand thread, reply to specific comment
        await asyncio.sleep(1)

    async def upvote(self, permalink: str) -> None:
        # TODO: open permalink, click upvote arrow
        await asyncio.sleep(1)

    def plan_actions(self) -> list[Callable[[], Any]]:
        return [self.ensure_logged_in]
