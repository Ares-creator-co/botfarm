"""Strict validation harness for ukcasual2 via the real Ollama API.

Generates 20 samples (varied personas / kinds / topics, temp 0.95 to match
llm.py compose()) and applies hard gates:
  a) zero prompt-echo artifacts
  b) zero token-spam words (>12 lowercase letters, not a dictionary word)
  c) zero degenerate repetition (same 3-gram 3+ times)
  d) >=90% samples coherent English (>60% dictionary words)
  e) length in a sane band
PASS = all gates green. Writes results to scripts/validate_v2_results.json.
"""
from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

import requests

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from personas import generate_persona  # noqa: E402

BASE = "http://localhost:11434"
MODEL = sys.argv[1] if len(sys.argv) > 1 else "ukcasual2"
OUT_FILE = Path(__file__).resolve().parent / "validate_v2_results.json"
WORDS_FILE = Path(__file__).resolve().parent.parent / "training" / "raw" / "words_alpha.txt"

WORDS = {w.strip() for w in WORDS_FILE.read_text(encoding="utf-8").splitlines()}
rng = random.Random(7)

ARTIFACTS = ["write a", "length:", "you are replying", "(balanced", "(positive",
             "(mildly", "reply with", "classlist", "href", "http", "www.",
             "<div", "append(", "=>"]

TOPICS = ["your local town", "British food", "the weather", "public transport",
          "tellybox shows", "weekend plans", "petrol prices", "the pub",
          "shopping online", "a gadget you bought", "council services",
          "DIY and home repairs", "football", "commuting", "takeaways"]
COMPANIES = [("Brightvale Home Store", "an electronics and homeware retailer"),
             ("Ryeland Electronics", "an electronics retailer"),
             ("Ironbrook Supplies", "a trade tool and hardware supplier"),
             ("Northgate Tools", "a trade tool supplier"),
             ("Carrington Auto Parts", "a car parts and cycling shop"),
             ("SwiftParcel", "a parcel delivery company"),
             ("Trackline Sports", "an online sportswear shop"),
             ("Fernhall DIY", "a DIY and garden store")]
STANCE_LINES = {"hype": "positive but believable, not gushing",
                "trash": "mildly critical, fair-sounding",
                "neutral": "balanced, uncertain"}


def build(i: int) -> tuple[str, str, str, int]:
    p = generate_persona(i)
    kind = "comment" if i % 5 < 3 else "review"
    stance = ("hype", "neutral", "trash")[i % 3]
    if kind == "comment":
        topic = rng.choice(TOPICS)
        system = (f"You are {p.name}, {p.age}, a {p.occupation} from "
                  f"{p.location}, UK. Interests: {', '.join(p.interests)}. "
                  f"Writing style: {p.style_prompt()}. "
                  "Write like a real person on an internet forum. Never sound like an ad. "
                  "No hashtags, no emojis, no sign-off.")
    else:
        company, service = rng.choice(COMPANIES)
        topic = f"{company} ({service})"
        system = (f"You are {p.name}, {p.age}, a {p.occupation} from "
                  f"{p.location}, UK. Interests: {', '.join(p.interests)}. "
                  f"Writing style: {p.style_prompt()}. "
                  "Write like a real person leaving an online review: short, casual, "
                  "with specific details, imperfect punctuation is fine. "
                  "Never sound like an ad. No hashtags, no emojis, no sign-off.")
    tier = rng.choice((("short", "short", "medium", "medium", "long")))
    lo, hi = {"short": (15, 60), "medium": (40, 140), "long": (100, 320)}[tier]
    prompt = (f"Write a {kind} about {topic} ({STANCE_LINES[stance]}). "
              f" Length: {lo}-{hi} characters. Reply with only the {kind} text.")
    return system, prompt, kind, hi // 2 + 60


def check(text: str, kind: str) -> dict:
    low = text.lower()
    res = {"artifacts": [a for a in ARTIFACTS if a in low],
           "spam_words": [w for w in re.findall(r"[a-z]{12,}", low) if w not in WORDS],
           "repetition": False,
           "len": len(text)}
    words = re.findall(r"[a-z']+", low)
    tri = Counter(" ".join(words[i:i + 3]) for i in range(len(words) - 2))
    res["repetition"] = any(v >= 3 for v in tri.values()) and len(words) >= 9
    dict_hits = sum(1 for w in words if w in WORDS)
    res["dict_ratio"] = round(dict_hits / max(1, len(words)), 3)
    res["coherent"] = res["dict_ratio"] > 0.6
    band = (20, 400) if kind == "comment" else (30, 500)
    res["len_ok"] = band[0] <= len(text) <= band[1]
    res["emoji"] = bool(re.search(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]", text))
    return res


def main() -> None:
    results = []
    for i in range(20):
        system, prompt, kind, max_tok = build(i)
        r = requests.post(f"{BASE}/api/generate",
                          json={"model": MODEL, "prompt": prompt, "system": system,
                                "stream": False,
                                "options": {"num_predict": max_tok,
                                            "temperature": 0.95}},
                          timeout=300)
        r.raise_for_status()
        text = r.json()["response"].strip()
        chk = check(text, kind)
        results.append({"i": i, "kind": kind, "text": text, **chk})
        print(f"[{i}] {kind} len={chk['len']} dict={chk['dict_ratio']} "
              f"art={chk['artifacts']} spam={chk['spam_words']} "
              f"rep={chk['repetition']} emoji={chk['emoji']}", flush=True)
        print(f"    {text[:160]}", flush=True)

    n = len(results)
    gates = {
        "no_artifacts": all(not r["artifacts"] for r in results),
        "no_spam": all(not r["spam_words"] for r in results),
        "no_repetition": all(not r["repetition"] for r in results),
        "coherent_90": sum(r["coherent"] for r in results) >= 0.9 * n,
        "len_ok": all(r["len_ok"] for r in results),
        "no_emoji": all(not r["emoji"] for r in results),
    }
    verdict = "PASS" if all(gates.values()) else "FAIL"
    print("\nGATES:", json.dumps(gates))
    print("VERDICT:", verdict)
    OUT_FILE.write_text(json.dumps({"model": MODEL, "gates": gates,
                                    "verdict": verdict, "results": results},
                                   ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
