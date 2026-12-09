"""Build training/data_v2.jsonl: strictly cleaned comment + review pairs.

User/system prompts match llm.py compose() exactly. Completions are filtered:
no prompt-echo artifacts, no HTML/JS, no URLs, no emojis, no token spam
(long non-dictionary words), sane length bands, deduped (exact + Jaccard>0.8),
over-represented phrases capped.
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

from humanize import similarity  # noqa: E402
from personas import generate_persona  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE / "data_v2.jsonl"
RAW = HERE / "raw"
TP_RAW = RAW / "trustpilot_raw.jsonl"
WORDS_FILE = RAW / "words_alpha.txt"
rng = random.Random(2026)

N_COMMENTS = 1000
N_REVIEWS = 600
CAP = 2000

ARTIFACTS = ["write a", "length:", "you are replying", "(balanced", "(positive",
             "(mildly", "reply with", "classpath", "classlist", "classlist",
             "document.", "getelement", "queryselector", "console.log",
             "function(", "=>", "{", "}", "<", ">", "http://", "https://",
             "www.", ".com", ".co.uk", "classList", "append(", "href", "<div"]
BAD_SUBSTR = [a.lower() for a in ARTIFACTS]
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u2190-\u21FF]")
ALLOWED_NONASCII = set("£\u2018\u2019\u201c\u201d\u2013\u2014\u2026")

COMMENT_LEN = (40, 300)
REVIEW_LEN = (60, 400)

# compose()'s _LENGTHS tiers; review long band mirrors v1 data
TIERS = {"short": (15, 60), "medium": (40, 140), "long": (100, 320)}
REVIEW_LONG = (40, 500)

WORDS = {w.strip() for w in WORDS_FILE.read_text(encoding="utf-8").splitlines() if w.strip()}
PHRASE_CAP = 8
shingles: Counter[str] = Counter()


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
    # at least 4 real words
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


STANCE_LINES = {"hype": "positive but believable, not gushing",
                "trash": "mildly critical, fair-sounding",
                "neutral": "balanced, uncertain"}
TOPICS = ["your local town", "British food", "the weather", "public transport",
          "tellybox shows", "weekend plans", "petrol prices", "the pub",
          "shopping online", "a gadget you bought", "council services",
          "DIY and home repairs", "football", "commuting", "takeaways"]


def system_prompt(forum: bool) -> str:
    p = generate_persona(rng.randint(0, 500))
    tail = ("Write like a real person leaving an online review: short, casual, "
            "with specific details, imperfect punctuation is fine. "
            if not forum else
            "Write like a real person on an internet forum. ")
    return (
        f"You are {p.name}, {p.age}, a {p.occupation} from "
        f"{p.location}, UK. Interests: {', '.join(p.interests)}. "
        f"Writing style: {p.style_prompt()}. "
        + tail +
        "Never sound like an ad. No hashtags, no emojis, no sign-off."
    )


def user_prompt(kind: str, topic: str, stance: str, lo: int, hi: int, extra: str = "") -> str:
    line = STANCE_LINES[stance]
    return (f"Write a {kind} about {topic} ({line}). "
            f"{extra} Length: {lo}-{hi} characters. Reply with only the {kind} text.")


def make_example(text: str, kind: str, topic: str, stance: str) -> dict:
    lo, hi = TIERS["short"], None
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
        {"role": "system", "content": system_prompt(kind == "comment")},
        {"role": "user", "content": user_prompt(kind, topic, stance, lo, hi)},
        {"role": "assistant", "content": text},
    ]}


def parse_zst(max_comments: int) -> list[str]:
    import io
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
    comments: list[str] = []
    seen: list[str] = []
    rejected: Counter[str] = Counter()
    pool = parse_zst(max_comments=6000)
    rng.shuffle(pool)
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

    examples = [make_example(c, "comment", rng.choice(TOPICS),
                             rng.choice(["hype", "trash", "neutral"]))
                for c in comments]
    examples += [make_example(c, "review", f"{company} ({service})", stance)
                 for c, company, service, stance in rev_items]
    rng.shuffle(examples)
    OUT.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in examples),
                   encoding="utf-8")
    print(f"wrote {len(examples)} examples -> {OUT}")


if __name__ == "__main__":
    main()
