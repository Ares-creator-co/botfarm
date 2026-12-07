import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import farm


async def main() -> None:
    while True:
        try:
            await farm.run(run_once=True)
        except Exception:
            farm.log.exception("loop pass failed")
        await asyncio.sleep(300)


if __name__ == "__main__":
    asyncio.run(main())
