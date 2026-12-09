from __future__ import annotations

import json
import random
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from config import settings

sys.path.insert(0, str(Path(__file__).resolve().parent / "training"))
from style_tags import PERSONA_VOICE_OVERRIDES, STYLE_IDS, STYLE_TAGS  # noqa: E402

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
    voice_tag: str = ""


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
        # voice-tagged personas return the FIXED descriptor string from
        # style_tags.py — identical vocabulary to training data (ukcasual3)
        if s.voice_tag in STYLE_TAGS:
            return STYLE_TAGS[s.voice_tag]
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
        voice_tag=rng.choice(STYLE_IDS),
    ))


def derive_name_from_email(email: str | None) -> str | None:
    """Derive a human name from an email local part.

    'aioyoumii' -> 'Aio Youmi', 'jim.smith42' -> 'Jim Smith',
    'goalgosms' -> None-style fallback returns None when nothing
    name-like is found (caller then uses a random name).
    """
    if not email or "@" not in email:
        return None
    local = email.split("@")[0]
    local = re.sub(r"\d+$", "", local)          # trailing digits
    parts = [p for p in re.split(r"[._-]+", local) if p]
    if len(parts) >= 2:
        tokens = parts[:3]
    else:
        # camelCase or mixed: split on case boundaries
        tokens = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", parts[0] if parts else "")
        if len(tokens) >= 2:
            tokens = tokens[:3]
        elif len(parts) == 1 and 5 <= len(parts[0]) <= 12:
            # single blob like 'aioyoumii': split at a vowel->consonant boundary
            w = parts[0]
            mid = len(w) // 2
            split = None
            for off in (0, -1, 1, -2, 2, -3, 3):
                i = mid + off
                if (3 <= i <= len(w) - 2 and w[i].isalpha()
                        and w[i] not in "aeiou" and w[i - 1] in "aeiouy"):
                    split = i
                    break
            if split is None:
                split = mid
            a, b = w[:split], w[split:]
            # collapse doubled trailing letters ("youmii" -> "youmi")
            while len(b) > 2 and b[-1] == b[-2]:
                b = b[:-1]
            tokens = [a, b]
        else:
            return None
    if not tokens or any(not t.isalpha() for t in tokens):
        return None
    # reject unpronounceable blobs: each token needs a vowel OR dictionary hit
    words = _load_words()
    for t in tokens:
        tl = t.lower()
        vowel_ratio = sum(c in "aeiouy" for c in tl) / len(tl)
        if len(t) < 2 or (vowel_ratio < 0.4 and tl not in words):
            return None
    return " ".join(t.capitalize() for t in tokens)


_WORDS: set[str] | None = None


def _load_words() -> set[str]:
    global _WORDS
    if _WORDS is None:
        path = Path(r"C:\botfarm\training\raw\words_alpha.txt")
        try:
            _WORDS = {w.strip() for w in path.read_text(encoding="utf-8").splitlines()}
        except Exception:
            _WORDS = set()
    return _WORDS


def persona_for_email(email: str | None, index: int, seed: int = 42) -> Persona:
    """Persona for a new account: name derived from the email when possible."""
    persona = generate_persona(index, seed)
    derived = derive_name_from_email(email)
    if derived:
        persona.name = derived
    return persona


def generate_persona(index: int, seed: int = 42) -> Persona:
    rng = random.Random(f"{seed}:{index}")
    occupation = rng.choice(OCCUPATIONS)
    persona = Persona(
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
    if persona.name in PERSONA_VOICE_OVERRIDES:
        persona.style["voice_tag"] = PERSONA_VOICE_OVERRIDES[persona.name]
    return persona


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
