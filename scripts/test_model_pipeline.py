"""Pipeline QA: per-persona generation via llm.compose + style/artifact gates.

Usage: python scripts/test_model_pipeline.py --tag before|after
Writes scripts/pipeline_results_<tag>.json and prints a PASS/FAIL table.
Read-only with respect to data/accounts.csv, data/profiles.json.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, ROOT)

from llm import compose  # noqa: E402
from personas import load_or_create_personas  # noqa: E402

WORDS = {
    w.strip() for w in
    (ROOT / "training" / "raw" / "words_alpha.txt").read_text(encoding="utf-8").splitlines()
    if w.strip()
}

ARTIFACTS = [
    "write a ", "length:", "you are replying", "(balanced", "(positive",
    "(mildly", "reply with", "writing style", "uk casual", "sound natural",
    "stance", "no hashtags", "no emojis",
]
EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF"
    "\U0001F900-\U0001F9FF\uFE0F\u200D]"
)

TOPICS = [
    "a new coffee shop that opened in town",
    "an electric kettle that broke after two months",
    "the local football team's season so far",
    "a budgeting app someone recommended",
    "a cheap dentist filling",
    "a second-hand mountain bike off Facebook Marketplace",
    "the council fixing the potholes on the high street",
    "a takeaway that changed hands recently",
]
KIND_STANCE_PLAN = [
    ("comment", "hype"),
    ("comment", "trash"),
    ("review", "neutral"),
]


def long_word_problems(text: str) -> list[str]:
    bad = []
    for w in re.findall(r"[A-Za-z]{12,}", text):
        if w.lower() in WORDS or w.istitle():
            continue
        bad.append(w)
    return bad


def typo_words(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z]{4,}", text.lower()):
        if w not in WORDS:
            out.append(w)
    return out


def check_output(text: str, voice: str, kind: str) -> tuple[list[str], list[str]]:
    problems: list[str] = []
    warns: list[str] = []
    low = text.lower()
    hits = [a for a in ARTIFACTS if a in low]
    if hits:
        problems.append("artifact:" + "|".join(hits))
    bad_long = long_word_problems(text)
    if bad_long:
        problems.append("longword:" + "|".join(bad_long))
    if EMOJI_RE.search(text):
        problems.append("emoji")

    if voice == "lowercase-and-fast":
        if any(c.isupper() for c in text):
            problems.append("not-lowercase")
    elif voice == "punctuation-light":
        n_punct = text.count(",") + text.count(".")
        if n_punct > 2:
            problems.append(f"too-much-punct({n_punct})")
    elif voice == "caps-emphasizer":
        if not re.search(r"\b[A-Z]{2,}\b", text):
            problems.append("no-caps-word")
    elif voice == "short-and-blunt":
        limit = 80 if kind == "comment" else 200
        if len(text) >= limit:
            problems.append(f"too-long({len(text)}>={limit})")
    elif voice == "typo-prone":
        tw = typo_words(text)
        if not tw:
            warns.append("no-typos-found")
        elif len(tw) >= 4:
            warns.append(f"many-typos({len(tw)})")
    return problems, warns


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="run")
    args = ap.parse_args()

    personas = load_or_create_personas()
    results = []
    for pi, persona in enumerate(personas):
        voice = persona.style.get("voice_tag", "")
        for oi, (kind, stance) in enumerate(KIND_STANCE_PLAN):
            topic = TOPICS[(pi * 3 + oi) % len(TOPICS)]
            rng = random.Random(f"qa:{persona.id}:{oi}")
            out = compose(persona, topic, kind=kind, stance=stance, rng=rng)
            problems, warns = check_output(out, voice, kind)
            results.append({
                "persona": persona.name, "id": persona.id, "voice": voice,
                "kind": kind, "stance": stance, "topic": topic,
                "text": out, "len": len(out),
                "problems": problems, "warns": warns,
                "verdict": "FAIL" if problems else "PASS",
            })

    by_persona: dict[str, list[dict]] = {}
    for r in results:
        by_persona.setdefault(f"{r['id']} {r['persona']} [{r['voice']}]", []).append(r)

    print(f"\n=== PIPELINE QA  tag={args.tag} ===")
    total_pass = 0
    for label, rows in by_persona.items():
        marks = []
        for r in rows:
            mark = r["verdict"]
            if r["problems"]:
                mark += " (" + ", ".join(r["problems"]) + ")"
            if r["warns"]:
                mark += " [" + ", ".join(r["warns"]) + "]"
            marks.append(f"{r['kind']}/{r['stance']}: {mark}")
            if r["verdict"] == "PASS":
                total_pass += 1
        print(f"\n{label}")
        for m in marks:
            print(f"  {m}")
        for r in rows:
            print(f"  - ({r['kind']}, {r['stance']}, len={r['len']}) {r['text']!r}")

    print(f"\nTOTAL: {total_pass}/{len(results)} PASS")
    out_file = ROOT / "scripts" / f"pipeline_results_{args.tag}.json"
    out_file.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"results -> {out_file}")


if __name__ == "__main__":
    main()
