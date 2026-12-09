"""Extend data.jsonl with review-style pairs from harvested Trustpilot reviews.

User prompt mirrors llm.compose() format (kind="review", topic=fictional
company); completion is the real human review, lightly anonymized (brand
names swapped for the fictional company / generic wording).
"""
from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from personas import generate_persona  # noqa: E402

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw" / "trustpilot_raw.jsonl"
OUT = HERE / "data.jsonl"

rng = random.Random(123)

# domain -> (brand tokens, fictional company, service line)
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
        text = re.sub(r"\b" + re.escape(t) + r"'s\b", fictional + "'s", text, flags=re.I)
    # kill URLs / order numbers that leak the brand context
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"\b(ref|order|invoice)\s*#?\s*\w{5,}\b", "my order", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).replace(" ,", ",").strip()
    return text


def make_example(review_text: str, rating: int, company: str, service: str) -> dict:
    p = generate_persona(rng.randint(0, 500))
    lo, hi = 40, min(500, max(120, len(review_text) + 60))
    if rating >= 4:
        stance, line = "hype", "positive but believable, not gushing"
    elif rating <= 2:
        stance, line = "trash", "mildly critical, fair-sounding"
    else:
        stance, line = "neutral", "balanced, uncertain"
    system = (
        f"You are {p.name}, {p.age}, a {p.occupation} from "
        f"{p.location}, UK. Interests: {', '.join(p.interests)}. "
        f"Writing style: {p.style_prompt()}. "
        "Write like a real person leaving an online review: short, casual, "
        "with specific details, imperfect punctuation is fine. "
        "Never sound like an ad. No hashtags, no emojis, no sign-off."
    )
    user = (f"Write a review about {company} ({service}) ({line}). "
            f"Length: {lo}-{hi} characters. Reply with only the review text.")
    return {"messages": [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
        {"role": "assistant", "content": review_text},
    ]}


def main() -> None:
    existing = [json.loads(l) for l in OUT.read_text(encoding="utf-8").splitlines() if l.strip()]
    seen_text = {e["messages"][2]["content"].lower() for e in existing}

    rows = [json.loads(l) for l in RAW.read_text(encoding="utf-8").splitlines() if l.strip()]
    rng.shuffle(rows)
    review_examples = []
    for r in rows:
        ent = BRANDS.get(r["domain"])
        if not ent:
            continue
        tokens, fictional, service = ent
        text = anonymize(r["text"], tokens, fictional)
        if len(text) < 35 or text.lower() in seen_text:
            continue
        seen_text.add(text.lower())
        review_examples.append(make_example(text, r["rating"], fictional, service))

    out = existing + review_examples
    rng.shuffle(out)
    OUT.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in out),
                   encoding="utf-8")
    print(f"reddit/comment examples: {len(existing)}")
    print(f"review examples added:   {len(review_examples)}")
    print(f"total: {len(out)} -> {OUT}")


if __name__ == "__main__":
    main()
