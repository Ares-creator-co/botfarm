"""Build training/data_v3.jsonl: style-conditioned UK-casual pairs.

Takes the v2 sources (reddit comments + trustpilot reviews in training/raw/),
applies the same cleaning gates, then assigns each example to one of 8 voice
styles and TRANSFORMS the text into that style. The system prompt embeds the
exact fixed style descriptor from style_tags.py, in the same format llm.py
compose() emits at runtime ("Writing style: <desc>.").
"""
from __future__ import annotations

import io
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

import zstandard

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from humanize import similarity  # noqa: E402
from personas import generate_persona  # noqa: E402
from style_tags import STYLE_IDS, STYLE_TAGS  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE / "data_v3.jsonl"
RAW = HERE / "raw"
TP_RAW = RAW / "trustpilot_raw.jsonl"
WORDS_FILE = RAW / "words_alpha.txt"
rng = random.Random(2026)

N_COMMENTS = 2100
N_REVIEWS = 1300
CAP = 4000

ARTIFACTS = ["write a", "length:", "you are replying", "(balanced", "(positive",
             "(mildly", "reply with", "classpath", "classlist", "classlist",
             "document.", "getelement", "queryselector", "console.log",
             "function(", "=>", "{", "}", "<", ">", "http://", "https://",
             "www.", ".com", ".co.uk", "classList", "append(", "href", "<div"]
BAD_SUBSTR = [a.lower() for a in ARTIFACTS]
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u2190-\u21FF]")
ALLOWED_NONASCII = set("£\u2018\u2019\u201c\u201d\u2013\u2014\u2026")

COMMENT_LEN = (25, 300)   # slightly wider than v2: styles shrink/trim text
REVIEW_LEN = (35, 400)

TIERS = {"short": (15, 60), "medium": (40, 140), "long": (100, 320)}
REVIEW_LONG = (40, 500)

WORDS = {w.strip() for w in WORDS_FILE.read_text(encoding="utf-8").splitlines() if w.strip()}
PHRASE_CAP = 8
shingles: Counter[str] = Counter()

_CONTRACTIONS = [
    (r"\bgoing to\b", "gonna"),
    (r"\bkind of\b", "kinda"),
    (r"\bsort of\b", "sorta"),
    (r"\bwant to\b", "wanna"),
    (r"\bdon't know\b", "dunno"),
    (r"\bcannot\b", "can't"),
    (r"\bit is\b", "it's"),
    (r"\bthat is\b", "that's"),
]
_CONTRACTION_FULL = [
    (r"\bgonna\b", "going to"),
    (r"\bkinda\b", "kind of"),
    (r"\bsorta\b", "sort of"),
    (r"\bwanna\b", "want to"),
    (r"\bdunno\b", "do not know"),
    (r"\bwon't\b", "will not"),
    (r"\bdon't\b", "do not"),
    (r"\bcan't\b", "cannot"),
    (r"\bisn't\b", "is not"),
    (r"\bdoesn't\b", "does not"),
    (r"\bit's\b", "it is"),
    (r"\bthat's\b", "that is"),
    (r"\bI'm\b", "I am"),
    (r"\bthey're\b", "they are"),
]
_ASIDES = ["not gonna lie", "if I am honest", "which surprised me a bit",
           "and that is saying something", "for what it is worth",
           "though I could be wrong", "like I say"]
_TRAILERS = ["tbh", "tbf", "imo", "ngl", "to be fair", "or something"]


def spam_word(word: str) -> bool:
    if len(word) < 12:
        return False
    return word not in WORDS


def clean_completion(text: str, kind: str) -> str | None:
    text = re.sub(r"\s+", " ", (text or "")).strip().strip("\"' ")
    lo, hi = COMMENT_LEN if kind == "comment" else REVIEW_LEN
    if not (lo <= len(text) <= hi):
        return None
    low = text.lower()
    if any(a in low for a in BAD_SUBSTR):
        return None
    if EMOJI.search(text):
        return None
    if any(ch for ch in text if ord(ch) > 127 and ch not in ALLOWED_NONASCII):
        return None
    if not text[0].isascii():
        return None
    raw_words = re.findall(r"[A-Za-z']+", text)
    if len(raw_words) < 5:
        return None
    if sum(1 for w in raw_words if w.lower() in WORDS or w.lower() in ("i", "a")) < 0.6 * len(raw_words):
        return None
    if any(spam_word(w.lower()) for w in raw_words):
        return None
    if re.search(r"(\b\w+\b)( \1){3,}", text, re.I):
        return None
    return text


def dedupe_ok(text: str, seen: list[str]) -> bool:
    t = text.lower()
    if any(t == s.lower() for s in seen):
        return False
    for s in seen:
        if similarity(text, s) > 0.8:
            return False
    return True


def phrase_cap_ok(text: str) -> bool:
    ws = [w.lower() for w in re.findall(r"[A-Za-z']+", text)]
    good = 0
    total = 0
    for i in range(len(ws) - 5):
        key = " ".join(ws[i:i + 6])
        total += 1
        if shingles[key] < PHRASE_CAP:
            good += 1
    if total and good / total < 0.5:
        return False
    for i in range(len(ws) - 5):
        shingles[" ".join(ws[i:i + 6])] += 1
    return True


# ---------------------------------------------------------------- transforms

_TYPO_SAFE = re.compile(r"^[A-Za-z]{4,9}$")


def _typo_word(word: str) -> str:
    w = word.strip(".,!?\"'")
    if not _TYPO_SAFE.match(w):
        return word
    i = rng.randrange(1, len(w) - 1)
    if rng.random() < 0.5:
        j = min(i + 1, len(w) - 1)
        if i == j:
            return word
        return word[:i] + w[j] + w[i] + word[j + 1:]
    return word[:i] + word[i + 1:]


def _inject_typos(text: str, rate: float) -> str:
    words = text.split()
    idxs = [i for i, w in enumerate(words) if _TYPO_SAFE.match(w.strip(".,!?\"'"))]
    n = min(len(idxs), int(len(idxs) * rate) or (1 if idxs else 0))
    for i in rng.sample(idxs, k=n):
        w = words[i]
        words[i] = _typo_word(w) + (w[len(w.strip(".,!?\"'")):] or "")
    return " ".join(words)


def st_lowercase(text: str) -> str:
    text = text.lower()
    text = re.sub(r"(\w)\.(\s|$)", r"\1\2", text)     # drop most full stops
    text = re.sub(r"(\w),(\s)", r"\1\2", text)         # drop most commas
    if rng.random() < 0.3:
        text = re.sub(r" no problem | ", " ", text, count=1)  # noop variety
    return text


def st_punct_light(text: str) -> str:
    text = text.replace(",", "")
    sents = [s.strip() for s in text.split(". ") if s.strip()]
    if len(sents) > 1 and rng.random() < 0.7:
        text = " ".join(s for s in sents if s.endswith(".")).rstrip(".")
        # rejoin with no full stop between most sentences
        parts = re.split(r"(?<=\w)\. (?=[A-Za-z])", " ".join(sents))
        keep = [p.rstrip(".") for p in parts]
        for _ in range(len(keep) - 1):
            if rng.random() < 0.7 and len(keep) > 1:
                i = rng.randrange(len(keep) - 1)
                keep[i] = keep[i] + " " + keep.pop(i + 1)
        text = ". ".join(keep)
    text = re.sub(r"\.\s*$", "", text) if rng.random() < 0.5 else text
    return text


def st_typo(text: str) -> str:
    return _inject_typos(text, rng.choice([0.14, 0.18, 0.22]))


def st_formal(text: str) -> str:
    for pat, repl in _CONTRACTION_FULL:
        text = re.sub(pat, repl, text, flags=re.I)
    # ensure capitalised sentence starts and proper full stops
    text = ". ".join(s.strip().capitalize() for s in text.split(". ") if s.strip())
    if not text.endswith((".", "!", "?")):
        text += "."
    text = text.replace("!", ".")
    return text


def st_rambler(text: str) -> str:
    sents = [s.strip() for s in re.split(r"(?<=\w)\. (?=[A-Z])", text) if s.strip()]
    if len(sents) >= 2 and rng.random() < 0.6:
        i = rng.randrange(len(sents) - 1)
        aside = rng.choice(_ASIDES)
        sents[i] = sents[i].rstrip(".") + f", {aside}, " + \
            sents[i + 1][0].lower() + sents[i + 1][1:]
        sents.pop(i + 1)
    text = " ".join(sents)
    if rng.random() < 0.5:
        text = text.rstrip(".!") + f", {rng.choice(_TRAILERS)}"
    if rng.random() < 0.4:
        text += f" anyway {rng.choice(_ASIDES)}."
    return text


def st_blunt(text: str) -> str:
    text = re.sub(r",\s*", " ", text)
    first = re.split(r"(?<=\w)\. (?=[A-Z])", text)[0]
    first = first.rstrip(".!")
    if len(first) < 15 and len(text) > len(first):
        second = re.split(r"(?<=\w)\. (?=[A-Z])", text)
        if len(second) > 1:
            first = first + ". " + second[1].rstrip(".")
    if not first.endswith((".", "!", "?")):
        first += "."
    return first


def st_caps(text: str) -> str:
    words = text.split()
    idxs = [i for i, w in enumerate(words)
            if len(w.strip(".,!?\"'")) >= 3 and w[0].isalpha()]
    for i in rng.sample(idxs, k=min(rng.randint(1, 2), len(idxs))):
        words[i] = words[i].upper()
    return " ".join(words)


def st_ellipsis(text: str) -> str:
    sents = re.split(r"(?<=\w)\. (?=[A-Z])", text)
    sents = [s.strip() for s in sents if s.strip()]
    for i in range(len(sents)):
        if rng.random() < 0.45:
            sents[i] = sents[i].rstrip(".") + "..."
    if rng.random() < 0.4:
        sents.append(rng.choice(["and yeah...", "not sure what else to say...",
                                 "still thinking about it...", "dunno..."]))
    return " ".join(sents)


TRANSFORMS = {
    "lowercase-and-fast": st_lowercase,
    "punctuation-light": st_punct_light,
    "typo-prone": st_typo,
    "formal-ish": st_formal,
    "chatty-rambler": st_rambler,
    "short-and-blunt": st_blunt,
    "caps-emphasizer": st_caps,
    "ellipsis-dragger": st_ellipsis,
}


def post_clean(text: str, style: str) -> str | None:
    """Re-check gates after transformation."""
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return None
    lo, hi = COMMENT_LEN if style != "short-and-blunt" else (15, 160)
    if not (lo <= len(text) <= hi):
        return None
    low = text.lower()
    if any(a in low for a in BAD_SUBSTR):
        return None
    if any(ch for ch in text if ord(ch) > 127 and ch not in ALLOWED_NONASCII):
        return None
    raw_words = re.findall(r"[A-Za-z']+", text)
    if len(raw_words) < 4:
        return None
    # typos allowed: just require >= 55% dictionary words
    if sum(1 for w in raw_words if w.lower() in WORDS or w.lower() in ("i", "a")) < 0.55 * len(raw_words):
        return None
    if any(spam_word(w.lower()) for w in raw_words):
        return None
    if re.search(r"(\b\w+\b)( \1){3,}", text, re.I):
        return None
    return text


def dedupe_any(text: str, seen: list[str]) -> bool:
    return dedupe_ok(text, seen)


# ---------------------------------------------------------------- prompts

STANCE_LINES = {"hype": "positive but believable, not gushing",
                "trash": "mildly critical, fair-sounding",
                "neutral": "balanced, uncertain"}
TOPICS = ["your local town", "British food", "the weather", "public transport",
          "tellybox shows", "weekend plans", "petrol prices", "the pub",
          "shopping online", "a gadget you bought", "council services",
          "DIY and home repairs", "football", "commuting", "takeaways"]


def system_prompt(style: str) -> str:
    p = generate_persona(rng.randint(0, 500))
    desc = STYLE_TAGS[style]
    return (
        f"You are {p.name}, {p.age}, a {p.occupation} from "
        f"{p.location}, UK. Interests: {', '.join(p.interests)}. "
        f"Writing style: {desc}. "
        "Write like a real person on an internet forum. "
        "Never sound like an ad. No hashtags, no emojis, no sign-off."
    )


def user_prompt(kind: str, topic: str, stance: str, lo: int, hi: int) -> str:
    line = STANCE_LINES[stance]
    return (f"Write a {kind} about {topic} ({line}). "
            f"Length: {lo}-{hi} characters. Reply with only the {kind} text.")


def make_example(text: str, style: str, kind: str, topic: str, stance: str) -> dict:
    n = len(text)
    if kind == "comment":
        if n <= 60:
            lo, hi = TIERS["short"]
        elif n <= 140:
            lo, hi = TIERS["medium"]
        else:
            lo, hi = TIERS["long"]
    else:
        if n <= 140:
            lo, hi = TIERS["medium"]
        elif n <= 320:
            lo, hi = TIERS["long"]
        else:
            lo, hi = REVIEW_LONG
    return {"messages": [
        {"role": "system", "content": system_prompt(style)},
        {"role": "user", "content": user_prompt(kind, topic, stance, lo, hi)},
        {"role": "assistant", "content": text},
    ]}


# ---------------------------------------------------------------- sources

def parse_zst(max_comments: int) -> list[str]:
    got: list[str] = []
    seen: set[str] = set()
    for zst in sorted(RAW.glob("*_comments.zst")):
        d = zstandard.ZstdDecompressor()
        with open(zst, "rb") as f:
            reader = io.TextIOWrapper(d.stream_reader(f), encoding="utf-8",
                                      errors="replace")
            for line in reader:
                if len(got) >= max_comments:
                    break
                try:
                    c = json.loads(line)
                except json.JSONDecodeError:
                    continue
                body = (c.get("body") or "").strip()
                if not (40 <= len(body) <= 320):
                    continue
                if body in ("[deleted]", "[removed]"):
                    continue
                if body.startswith(("#", "http", "/u/", "Edit:", "edit:", "OP ")):
                    continue
                if "![" in body or "](" in body or body.count("\n") > 2:
                    continue
                if c.get("author", "") in ("[deleted]", "AutoModerator"):
                    continue
                key = body.lower()
                if key in seen:
                    continue
                seen.add(key)
                got.append(body)
        print(f"  {zst.name}: candidates so far {len(got)}", flush=True)
    return got


BRANDS: dict[str, tuple[list[str], str, str]] = {
    "www.argos.co.uk": (["argos"], "Brightvale Home Store", "an electronics and homeware retailer"),
    "www.currys.co.uk": (["currys"], "Ryeland Electronics", "an electronics retailer"),
    "www.screwfix.com": (["screwfix"], "Ironbrook Supplies", "a trade tool and hardware supplier"),
    "www.toolstation.com": (["toolstation"], "Northgate Tools", "a trade tool supplier"),
    "www.halfords.com": (["halfords"], "Carrington Auto Parts", "a car parts and cycling shop"),
    "www.wilko.com": (["wilko"], "Marlowe Home", "a household goods retailer"),
    "www.dpd.co.uk": (["dpd"], "SwiftParcel", "a parcel delivery company"),
    "www.evri.com": (["evri", "hermes"], "SwiftParcel", "a parcel delivery company"),
    "www.matalan.co.uk": (["matalan"], "Colne Vale", "a clothing and homeware store"),
    "www.mandmdirect.com": (["mandm", "m&m", "mand m direct", "m and m"], "Trackline Sports", "an online sportswear shop"),
    "www.sportsdirect.com": (["sports direct", "sportsdirect"], "Trackline Sports", "a sportswear retailer"),
    "www.homebase.co.uk": (["homebase"], "Fernhall DIY", "a DIY and garden store"),
    "www.wickes.co.uk": (["wickes"], "Fernhall DIY", "a builders merchant and DIY store"),
    "www.scs.co.uk": (["scs"], "Oakline Interiors", "a flooring and sofa retailer"),
    "www.aos.com": (["aos"], "Aircrest Electricals", "an online electricals retailer"),
}


def anonymize(text: str, tokens: list[str], fictional: str) -> str:
    for t in sorted(tokens, key=len, reverse=True):
        text = re.sub(r"\b" + re.escape(t) + r"\b", fictional, text, flags=re.I)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"\b(ref|order|invoice)\s*#?\s*\w{5,}\b", "my order", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).replace(" ,", ",").strip()
    return text


def main() -> None:
    pool = parse_zst(max_comments=12000)
    rng.shuffle(pool)
    comments: list[str] = []
    seen: list[str] = []
    rejected: Counter[str] = Counter()
    for body in pool:
        if len(comments) >= N_COMMENTS:
            break
        c = clean_completion(body, "comment")
        if c is None:
            rejected["clean"] += 1
            continue
        if not dedupe_ok(c, seen):
            rejected["dup"] += 1
            continue
        if not phrase_cap_ok(c):
            rejected["phrase"] += 1
            continue
        seen.append(c)
        comments.append(c)
    print(f"clean comments: {len(comments)} (rejected: {dict(rejected)})", flush=True)

    rows = [json.loads(l) for l in TP_RAW.read_text(encoding="utf-8").splitlines() if l.strip()]
    rng.shuffle(rows)
    seen_r: list[str] = []
    rev_items: list[tuple[str, str, str, str]] = []
    for r in rows:
        if len(rev_items) >= N_REVIEWS:
            break
        ent = BRANDS.get(r["domain"])
        if not ent:
            continue
        tokens, fictional, service = ent
        text = anonymize(r["text"], tokens, fictional)
        c = clean_completion(text, "review")
        if c is None:
            continue
        if not dedupe_ok(c, seen_r):
            continue
        if not phrase_cap_ok(c):
            continue
        seen_r.append(c)
        rating = r.get("rating", 3)
        stance = "hype" if rating >= 4 else ("trash" if rating <= 2 else "neutral")
        rev_items.append((c, fictional, service, stance))
    print(f"clean reviews: {len(rev_items)}", flush=True)

    # balanced style assignment
    examples: list[dict] = []
    stats: Counter[str] = Counter()
    seen_final: list[str] = []

    def emit(source: str, text: str, kind: str, topic: str, stance: str) -> None:
        m = min(stats[s] for s in STYLE_IDS)
        style = rng.choice([s for s in STYLE_IDS if stats[s] == m])
        transformed = TRANSFORMS[style](text)
        transformed = post_clean(transformed, style)
        if transformed is None:
            return
        if not dedupe_any(transformed, seen_final):
            return
        seen_final.append(transformed)
        examples.append(make_example(transformed, style, kind, topic, stance))
        stats[style] += 1

    rng.shuffle(comments)
    for c in comments:
        if stats.total() >= 3300:
            break
        emit("comment", c, "comment", rng.choice(TOPICS),
             rng.choice(["hype", "trash", "neutral"]))
    for c, company, service, stance in rev_items:
        if stats.total() >= 3300:
            break
        emit("review", c, "review", f"{company} ({service})", stance)

    # top up any starved styles (reuses sources with the starved style; dedupe
    # still applies so only genuinely-new texts get in)
    leftovers = list(comments) + [c for c, _, _, _ in rev_items]
    rng.shuffle(leftovers)
    for style in STYLE_IDS:
        for c in leftovers:
            if stats[style] >= 380:
                break
            transformed = post_clean(TRANSFORMS[style](c), style)
            if transformed is None or not dedupe_any(transformed, seen_final):
                continue
            seen_final.append(transformed)
            kind = "comment"
            topic = rng.choice(TOPICS)
            examples.append(make_example(transformed, style, kind, topic,
                                         rng.choice(["hype", "trash", "neutral"])))
            stats[style] += 1

    rng.shuffle(examples)
    OUT.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in examples),
                   encoding="utf-8")
    print(f"wrote {len(examples)} examples -> {OUT}", flush=True)
    print("per-style:", dict(stats), flush=True)


if __name__ == "__main__":
    main()
