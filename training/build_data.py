"""Harvest real UK-casual Reddit comments + botfarm outputs -> training JSONL.

Format matches llm.py compose() exactly:
  system: persona-style system prompt (sampled from personas.py vocab)
  user:   "Write a comment about <topic> (...). Length: X-Y characters. ..."
  completion: the human comment (light humanize-style augmentation for
              botfarm output; raw for real human comments).
"""
from __future__ import annotations

import json
import random
import re
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from humanize import humanize_text  # noqa: E402
from personas import INTERESTS, TONES, generate_persona  # noqa: E402

OUT = Path(__file__).resolve().parent / "data.jsonl"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) botfarm-harvest/0.1"}
SUBS = ["CasualUK", "AskUK"]
rng = random.Random(42)


TOPICS = ["your local town", "British food", "the weather", "public transport",
          "tellybox shows", "weekend plans", "petrol prices", "the pub",
          "shopping online", "a gadget you bought", "council services",
          "DIY and home repairs", "football", "commuting", "takeaways"]


def parse_zst_files(max_comments: int = 500) -> list[dict]:
    """Parse pushshift zst dumps of UK city subreddits (real human comments)."""
    import io
    import zstandard

    raw_dir = Path(__file__).resolve().parent / "raw"
    got: list[dict] = []
    seen_bodies: set[str] = set()
    for zst in sorted(raw_dir.glob("*_comments.zst")):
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
                if not (30 <= len(body) <= 500):
                    continue
                if body in ("[deleted]", "[removed]", "[removed by mods]"):
                    continue
                if body.startswith(("#", "http", "/u/", "Edit:", "edit:")):
                    continue
                if "![" in body or "](" in body or body.count("\n") > 4:
                    continue
                if c.get("author", "") in ("[deleted]", "AutoModerator"):
                    continue
                key = body.lower()
                if key in seen_bodies:
                    continue
                seen_bodies.add(key)
                got.append({"body": body})
            print(f"  {zst.name}: total {len(got)}")
    return got


def fetch_subreddit(sub: str, after: str | None = None):
    url = f"https://old.reddit.com/r/{sub}/hot.json?limit=50"
    if after:
        url += f"&after={after}"
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    return r.json()


def fetch_comments(sub: str, post_id: str):
    r = requests.get(f"https://old.reddit.com/r/{sub}/comments/{post_id}.json?limit=100&depth=1",
                     headers=UA, timeout=30)
    r.raise_for_status()
    data = r.json()
    out = []
    for child in data[1]["data"]["children"]:
        c = child.get("data", {})
        body = (c.get("body") or "").strip()
        if not body or body in ("[deleted]", "[removed]"):
            continue
        # keep short-to-medium human comments, skip bot-ish / link-only
        if not (20 <= len(body) <= 600):
            continue
        if body.startswith(("#", "http", "Edit:", "edit:", "OP ")):
            continue
        if "!(" in body or "][" in body:  # markdown links/images
            continue
        out.append({"body": body, "title": c.get("link_title", ""), "sub": sub})
    return out


def collect_real(max_comments: int = 500) -> list[dict]:
    got: list[dict] = []
    for sub in SUBS:
        after = None
        seen_posts = 0
        while len(got) < max_comments // len(SUBS) and seen_posts < 12:
            try:
                listing = fetch_subreddit(sub, after)
            except Exception as e:
                print(f"  ! {sub} listing failed: {e}")
                break
            posts = [c["data"] for c in listing["data"]["children"]
                     if not c["data"].get("stickied")]
            if not posts:
                break
            for p in posts:
                try:
                    got.extend(fetch_comments(sub, p["id"]))
                except Exception as e:
                    print(f"  ! {sub}/{p['id']} failed: {e}")
                seen_posts += 1
                time.sleep(1.5)
                if len(got) >= max_comments // len(SUBS):
                    break
            after = listing["data"].get("after")
            if not after:
                break
    return got


def make_example(comment_text: str, topic: str, *, human: bool) -> dict:
    p = generate_persona(rng.randint(0, 500))
    lo, hi = 20, 320
    stance = rng.choice(["hype", "trash", "neutral"])
    stance_line = {"hype": "positive but believable, not gushing",
                   "trash": "mildly critical, fair-sounding",
                   "neutral": "balanced, uncertain"}[stance]
    system = (
        f"You are {p.name}, {p.age}, a {p.occupation} from "
        f"{p.location}, UK. Interests: {', '.join(p.interests)}. "
        f"Writing style: {p.style_prompt()}. "
        "Write like a real person on an internet forum. Never sound like an ad. "
        "No hashtags, no emojis, no sign-off."
    )
    user = (f"Write a comment about {topic} ({stance_line}). "
            f"Length: {lo}-{hi} characters. Reply with only the comment text.")
    completion = comment_text
    if not human:
        completion = humanize_text(completion, p, rng=rng)
    return {"messages": [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
        {"role": "assistant", "content": completion},
    ]}


def main() -> None:
    real = parse_zst_files(max_comments=int(sys.argv[1]) if len(sys.argv) > 1 else 500)
    examples = [make_example(c["body"], rng.choice(TOPICS), human=True) for c in real]
    print(f"real comments: {len(examples)}")

    # Augment with botfarm-generated output if it exists (self-distillation)
    gen_file = Path(__file__).resolve().parent / "generated.jsonl"
    if gen_file.exists():
        n = 0
        for line in gen_file.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            examples.append(make_example(rec["text"], rec.get("topic", "general"), human=False))
            n += 1
        print(f"botfarm examples: {n}")

    rng.shuffle(examples)
    OUT.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in examples),
                   encoding="utf-8")
    print(f"wrote {len(examples)} examples -> {OUT}")


if __name__ == "__main__":
    main()
