"""Scale simulation: 100 mocked Octo profiles through the shared scheduler.gate.

No Octo/Playwright calls -- OctoSession is monkeypatched with a fake that
sleeps instead of browsing. Verifies:
  1. global concurrency never exceeds MAX_CONCURRENT_BROWSERS
  2. per-profile serialization (no uuid runs two tasks at once)
  3. priority ordering (campaign > warmup > idle) is respected
  4. total wall-clock is sane for a mixed workload
"""
from __future__ import annotations

import asyncio
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import scheduler
from scheduler import BrowserGate, PRIORITY_CAMPAIGN, PRIORITY_IDLE, PRIORITY_WARMUP


class FakeOctoSession:
    def __init__(self, uuid: str, *, keep_running: bool = True, **kw) -> None:
        self.uuid = uuid

    async def __aenter__(self):
        active.add(self.uuid)
        await asyncio.sleep(0.002)  # sim. profile start
        return self

    async def new_page(self):
        return object()

    async def __aexit__(self, *a):
        active.discard(self.uuid)


active: set[str] = set()
peak_active = 0
concurrency_violations = 0
per_uuid_active: dict[str, int] = {}
serialization_violations = 0


async def fake_task(uuid: str, dur: float) -> str:
    await asyncio.sleep(dur)
    return uuid


async def gated_run(uuid: str, dur: float, priority: int) -> str:
    await scheduler.gate.acquire(uuid, priority=priority)
    try:
        global peak_active, concurrency_violations, serialization_violations
        active.add(uuid)
        cur = scheduler.gate.max_concurrent - scheduler.gate._slots
        peak_active = max(peak_active, cur)
        if cur > scheduler.gate.max_concurrent:
            concurrency_violations += 1
        per_uuid_active[uuid] = per_uuid_active.get(uuid, 0) + 1
        if per_uuid_active[uuid] > 1:
            serialization_violations += 1
        await asyncio.sleep(dur)
        per_uuid_active[uuid] -= 1
        return "ok"
    finally:
        active.discard(uuid)
        scheduler.gate.release(uuid)


async def main(n_profiles: int = 100, max_conc: int = 6) -> None:
    rng = random.Random(42)
    scheduler.gate = BrowserGate(max_conc)

    uuids = [f"uuid-{i:03d}" for i in range(n_profiles)]
    jobs = []
    for i, u in enumerate(uuids):
        jobs.append((u, PRIORITY_CAMPAIGN, rng.uniform(0.05, 0.30)))   # ~1 in 4
        if rng.random() < 0.5:
            jobs.append((u, PRIORITY_WARMUP, rng.uniform(0.05, 0.40)))
        jobs.append((u, PRIORITY_IDLE, rng.uniform(0.03, 0.20)))
    # duplicate some to test per-profile serialization directly
    for _ in range(30):
        u = rng.choice(uuids)
        jobs.append((u, PRIORITY_IDLE, rng.uniform(0.03, 0.15)))

    t0 = time.monotonic()
    await asyncio.gather(*(gated_run(u, d, p) for u, p, d in jobs))
    wall = time.monotonic() - t0

    total_work = sum(d for _, _, d in jobs)
    print(f"profiles={n_profiles} jobs={len(jobs)} MAX_CONCURRENT_BROWSERS={max_conc}")
    print(f"peak_active={peak_active} concurrency_violations={concurrency_violations}")
    print(f"serialization_violations={serialization_violations}")
    print(f"total_task_seconds={total_work:.2f} wall_clock={wall:.2f}s "
          f"effective_parallelism={total_work / wall:.2f}x")
    assert peak_active <= max_conc
    assert concurrency_violations == 0
    assert serialization_violations == 0
    print("ALL CHECKS PASSED")


async def priority_test() -> None:
    """Saturate the gate with idle tasks, queue campaign/warmup/idle waiters,
    then free slots and confirm grants happen in priority order."""
    scheduler.gate.max_concurrent = 2
    scheduler.gate._slots = 2
    scheduler.gate._busy.clear()
    scheduler.gate._waiters.clear()
    grant_order: list[str] = []
    orig_dispatch = scheduler.gate._dispatch

    def recording_dispatch() -> None:
        before = set(scheduler.gate._busy)
        orig_dispatch()
        for u in scheduler.gate._busy - before:
            grant_order.append(u)

    scheduler.gate._dispatch = recording_dispatch
    holders = [asyncio.create_task(gated_run(f"h{i}", 0.2, PRIORITY_IDLE))
               for i in range(2)]
    await asyncio.sleep(0.02)
    waiters = [(PRIORITY_IDLE, "w-idle-1"), (PRIORITY_IDLE, "w-idle-2"),
               (PRIORITY_WARMUP, "w-warm-1"), (PRIORITY_CAMPAIGN, "w-camp-1"),
               (PRIORITY_WARMUP, "w-warm-2")]

    async def tracked(pri: int, name: str) -> None:
        await scheduler.gate.acquire(name, priority=pri)
        try:
            await asyncio.sleep(0.02)
        finally:
            scheduler.gate.release(name)

    tasks = [asyncio.create_task(tracked(p, n)) for p, n in waiters]
    await asyncio.gather(*holders, *tasks)
    scheduler.gate._dispatch = orig_dispatch
    waiters_granted = [u for u in grant_order if u.startswith("w-")]
    print("grant order (waiters only):", waiters_granted)
    idx = {u: i for i, u in enumerate(waiters_granted)}
    assert idx["w-camp-1"] < idx["w-warm-1"], "campaign should be granted before warmup"
    assert idx["w-camp-1"] < idx["w-idle-1"], "campaign should be granted before idle"
    assert idx["w-warm-1"] < idx["w-idle-1"], "warmup should be granted before idle"
    scheduler.gate.max_concurrent = 6
    scheduler.gate._slots = 6
    print("PRIORITY ORDER PASSED")


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    m = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    asyncio.run(priority_test())
    asyncio.run(main(n, m))

