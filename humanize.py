"""Deliberate imperfection for generated text + Leo's similarity semantics.

Mirrors reputation-manager-ref/electron/store.mjs: Jaccard overlap of
stopword-filtered content words, cap 0.35, opener = first two content words.
"""
from __future__ import annotations

import random
import re

STOP = frozenset(
    "the and for with was were this that have has had from they their them been "
    "being very really just also but not you your our all any can will would "
    "could should about after before into over under more most some such than "
    "then there here what when where which who whom why how its it is are be to "
    "of in on at as by or if do did does done so we me my he she his her".split()
)

_CONTRACTIONS = [
    (r"\bgoing to\b", "gonna"),
    (r"\bkind of\b", "kinda"),
    (r"\bsort of\b", "sorta"),
    (r"\bwant to\b", "wanna"),
    (r"\bdon't know\b", "dunno"),
    (r"\bhave not\b", "haven't"),
    (r"\bit is\b", "it's"),
    (r"\bthat is\b", "that's"),
    (r"\bcannot\b", "can't"),
]

_TRAILERS = ["tbh", "tbf", "imo", "honestly", "ngl", "to be fair"]

# words whose single-vowel swap keeps them recognisable
_TYPO_SAFE = re.compile(r"^[a-z]{4,9}$")


def tokens(text: str) -> set[str]:
    text = (text or "").lower().replace(r"[^a-z0-9\s]", " ")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return {w for w in text.split() if len(w) > 2 and w not in STOP}


def opener(text: str) -> str:
    """First two content words — matching openers are the strongest template tell."""
    return " ".join(list(tokens(text or ""))[:2])


def similarity(a: str, b: str) -> float:
    """Jaccard overlap of meaningful words, 0..1 (Leo's semantics)."""
    A = tokens(a or "")
    B = tokens(b or "")
    if not A or not B:
        return 0.0
    shared = len(A & B)
    return shared / (len(A) + len(B) - shared)


def _typo(rng: random.Random, word: str) -> str:
    if not _TYPO_SAFE.match(word):
        return word
    i = rng.randrange(1, len(word) - 1)  # keep first letter (readability)
    if rng.random() < 0.5:  # swap adjacent letters
        j = min(i + 1, len(word) - 1)
        if i == j:
            return word
        return word[:i] + word[j] + word[i] + word[j + 1:]
    return word[:i] + word[i + 1:]  # skipped letter


def humanize_text(text: str, persona, rng: random.Random | None = None) -> str:
    """Apply a persona's deliberate imperfections. Meaning stays identical."""
    rng = rng or random.Random()
    text = (text or "").strip()
    if not text:
        return text

    st = getattr(persona, "style_obj", None)
    lower_p = getattr(st, "lowercase_start", 0.15) if st else 0.15
    trail_p = getattr(st, "trailing_thought", 0.25) if st else 0.25

    # 1. lowercase start (persona-driven tendency, dice still roll)
    if rng.random() < lower_p:
        text = text[0].lower() + text[1:]

    # 2. punctuation sloppiness: drop a comma, or add a stray double space
    if rng.random() < 0.35:
        m = list(re.finditer(r",\s", text))
        if m:
            hit = rng.choice(m)
            text = text[:hit.start()] + " " + text[hit.end():]
    elif rng.random() < 0.25:
        idx = text.find(" ")
        if idx > 0:
            text = text[:idx] + "  " + text[idx + 1:]

    # 3. casual contractions (1-2)
    n = rng.randint(1, 2)
    for pat, repl in rng.sample(_CONTRACTIONS, k=min(n, len(_CONTRACTIONS))):
        text = re.sub(pat, repl, text, count=1, flags=re.IGNORECASE)

    # 4. trailing thought
    if rng.random() < trail_p:
        text = text.rstrip(".! ") + f", {rng.choice(_TRAILERS)}"

    # 5. mild typos at low rate
    words = text.split()
    typo_targets = [i for i, w in enumerate(words)
                    if _TYPO_SAFE.match(w.strip(".,!?\"'"))]
    if typo_targets:
        for i in rng.sample(typo_targets, k=min(rng.randint(0, 2), len(typo_targets))):
            words[i] = _typo(rng, words[i].strip(".,!?\"'")) + \
                (words[i][len(words[i].strip(".,!?\"'")):] or "")
        text = " ".join(words)

    return text.strip()
