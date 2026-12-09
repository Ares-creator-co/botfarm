"""Smoke-test persona text generation quality via compose()."""
from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from llm import compose
from personas import load_or_create_personas

TOPICS = [
    "a new coffee shop that opened in town",
    "an electric kettle that stopped working after two months",
    "the local football team's season so far",
    "a budgeting app someone recommended",
    "getting a cavity filled at a cheap dentist",
    "a second-hand mountain bike from Facebook Marketplace",
]

KINDS = ["comment", "review", "post title"]

STANCES = ["hype", "trash", "neutral"]


def main() -> None:
    personas = load_or_create_personas(8)
    rng = random.Random(1234)
    n = 0
    for i in range(12):
        persona = personas[i % len(personas)]
        topic = TOPICS[i % len(TOPICS)]
        kind = KINDS[i % len(KINDS)]
        stance = STANCES[i % len(STANCES)]
        out = compose(persona, topic, kind=kind, stance=stance, rng=rng)
        n += 1
        print(f"--- [{n}] {persona.name} ({persona.location}), kind={kind}, stance={stance}, topic={topic!r}")
        print(out)
        print()


if __name__ == "__main__":
    main()
