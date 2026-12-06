from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from config import settings

FIRST_NAMES = ["Oliver", "Amelia", "Harry", "Isla", "Jack", "Sophia", "George", "Ava", "Noah", "Lily",
               "Charlie", "Freya", "Jacob", "Grace", "Thomas", "Poppy", "Oscar", "Elsie", "Leo", "Ivy"]
LAST_NAMES = ["Smith", "Jones", "Taylor", "Brown", "Williams", "Wilson", "Davies", "Evans", "Thomas",
              "Roberts", "Walker", "Wright", "Thompson", "White", "Hughes", "Green", "Hall", "Clarke"]
UK_LOCATIONS = ["Manchester", "Leeds", "Bristol", "Sheffield", "Newcastle", "Nottingham", "Cardiff",
                "Glasgow", "Edinburgh", "Birmingham", "Liverpool", "Southampton", "Norwich", "York",
                "Brighton", "Plymouth", "Leicester", "Coventry", "Belfast", "Aberdeen"]
OCCUPATIONS = ["nurse", "electrician", "primary teacher", "van driver", "bar manager", "accountant",
               "plasterer", "shop assistant", "software tester", "dental hygienist", "postman",
               "estate agent", "mechanic", "teaching assistant", "warehouse supervisor", "chef"]
INTERESTS = ["football", "cooking", "gardening", "runing", "history podcasts", "DIY", "gaming",
             "wild swimming", "baking", "birdwatching", "motorbikes", "knitting", "photography",
             "pub quizzes", "car boot sales", "true crime", "fishing", "real ale"]
TONES = ["plain and friendly", "dry humour", "slightly grumpy", "enthusiastic rambling",
         "short and blunt", "polite and detailed", "sarcastic streak", "chatty with tangents"]
QUIRKS = ["only posts in the evening", "checks phone on the bus commute", "binges on Sunday mornings",
          "writes during lunch break", "late-night lurker who replies at 1am", "posts from the loo",
          "weekend-only poster", "typo-prone, rarely edits"]


QUIRKS = ["only posts in the evening", "checks phone on the bus commute", "binges on Sunday mornings",
          "writes during lunch break", "late-night lurker who replies at 1am", "posts from the loo",
          "weekend-only poster", "typo-prone, rarely edits"]
SENTENCE_LENS = ["short punchy 5-12 words", "medium 10-20 words", "long rambly 15-35 words", "mixed"]
PUNCT_HABITS = ["normal", "barely uses commas", "ellipses a lot...", "lots of exclamation marks!",
                "no apostrophes", "dash fan - like this"]
FILLERS = ["honestly", "to be fair", "mind you", "at the end of the day", "yeah",
           "basically", "sort of", "granted", "like", "anyway", "properly", "class"]
TYPO_STYLES = ["swap-adjacent-letters", "skip-letter", "none", "rare"]


@dataclass
class Style:
    sentence_len: str = "mixed"
    punctuation: str = "normal"
    fillers: list[str] = field(default_factory=list)
    typo_style: str = "rare"
    typo_rate: float = 0.08
    lowercase_start: float = 0.15
    trailing_thought: float = 0.25
    caps_emphasis: bool = False


@dataclass
class Persona:
    id: str
    name: str
    age: int
    location: str
    occupation: str
    interests: list[str]
    tone: str
    quirk: str
    daily_routine: list[str] = field(default_factory=list)
    posting_hours: list[int] = field(default_factory=list)
    style: dict[str, Any] = field(default_factory=dict)

    def _style_obj(self) -> Style:
        return Style(**{k: v for k, v in self.style.items() if k in Style.__dataclass_fields__})

    @property
    def style_obj(self) -> Style:
        return self._style_obj()

    def style_prompt(self) -> str:
        s = self._style_obj()
        parts = [
            f"sentence length preference: {s.sentence_len}",
            f"punctuation habits: {s.punctuation}",
            f"occasional filler words: {', '.join(s.fillers) if s.fillers else 'none'}",
            f"typo style: {s.typo_style} (~{int(s.typo_rate * 100)}% of long words)",
            "lowercases the first letter of messages sometimes",
            "ends some messages with a casual afterthought like tbh/tbf" if s.trailing_thought >= 0.25
            else "rarely adds afterthoughts",
        ]
        if s.caps_emphasis:
            parts.append("sometimes uses CAPS for emphasis")
        return "; ".join(parts)


def _routine(rng: random.Random, occupation: str) -> list[str]:
    wake = rng.randint(6, 9)
    return [
        f"wakes around {wake}:0{rng.randint(0, 9)}, tea first",
        f"commutes to {occupation} shift by {wake + rng.randint(1, 2)}:30",
        "scrolls phone on commute, occasionally comments",
        "lunch break around 12:30-13:30, light browsing",
        f"home by {rng.randint(17, 19)}:00, dinner, proper posting window",
        f"bedtime {rng.randint(22, 24) % 24}:00-ish",
    ]


def _posting_hours(rng: random.Random) -> list[int]:
    hours = set()
    for _ in range(rng.randint(2, 4)):
        hours.add(rng.choice([7, 8, 12, 13, 17, 18, 19, 20, 21, 22, 23, 0, 1]))
    return sorted(hours)


def _style(rng: random.Random) -> dict[str, Any]:
    return asdict(Style(
        sentence_len=rng.choice(SENTENCE_LENS),
        punctuation=rng.choice(PUNCT_HABITS),
        fillers=rng.sample(FILLERS, k=rng.randint(1, 3)),
        typo_style=rng.choice(TYPO_STYLES),
        typo_rate=rng.choice([0.0, 0.05, 0.08, 0.12]),
        lowercase_start=rng.choice([0.05, 0.15, 0.3]),
        trailing_thought=rng.choice([0.1, 0.25, 0.4]),
        caps_emphasis=rng.random() < 0.2,
    ))


def generate_persona(index: int, seed: int = 42) -> Persona:
    rng = random.Random(f"{seed}:{index}")
    occupation = rng.choice(OCCUPATIONS)
    return Persona(
        id=f"persona_{index:03d}",
        name=f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}",
        age=rng.randint(22, 58),
        location=rng.choice(UK_LOCATIONS),
        occupation=occupation,
        interests=rng.sample(INTERESTS, k=rng.randint(3, 5)),
        tone=rng.choice(TONES),
        quirk=rng.choice(QUIRKS),
        daily_routine=_routine(rng, occupation),
        posting_hours=_posting_hours(rng),
        style=_style(rng),
    )


def load_or_create_personas(count: int | None = None, seed: int = 42,
                            path: Path | None = None) -> list[Persona]:
    path = path or settings.personas_file
    if path.exists():
        data: list[dict[str, Any]] = json.loads(path.read_text())
        if data:
            return [Persona(**p) for p in data]
    count = count or settings.profile_count
    personas = [generate_persona(i, seed) for i in range(count)]
    path.write_text(json.dumps([asdict(p) for p in personas], indent=2))
    return personas


if __name__ == "__main__":
    for p in load_or_create_personas(5)[:3]:
        print(f"{p.id}: {p.name}, {p.age}, {p.location}, {p.occupation} — {p.quirk}")
