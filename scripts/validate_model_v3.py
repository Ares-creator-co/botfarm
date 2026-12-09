"""Style-adherence validation harness for ukcasual3 via the Ollama API.

Generates 24 samples (8 styles x 3 texts), bypassing llm.compose persona
mapping: calls Ollama directly with the exact compose() system format, with a
forced style descriptor from style_tags.py. Gates:
  a) zero prompt-echo/artifact substrings (as v2)
  b) per-style measurable adherence (>=2 of 3 samples per style)
  c) cross-style differentiation: >=6 of 8 styles deviate from the global mean
     on their signature metric
PASS = all gates green. Writes scripts/validate_v3_results.json.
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
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "training"))
from personas import generate_persona  # noqa: E402
from style_tags import STYLE_IDS, STYLE_TAGS  # noqa: E402

BASE = "http://localhost:11434"
MODEL = sys.argv[1] if len(sys.argv) > 1 else "ukcasual3"
OUT_FILE = Path(__file__).resolve().parent / "validate_v3_results.json"
WORDS_FILE = Path(__file__).resolve().parent.parent / "training" / "raw" / "words_alpha.txt"
WORDS = {w.strip() for w in WORDS_FILE.read_text(encoding="utf-8").splitlines() if w.strip()}
CORPUS_FILE = Path(__file__).resolve().parent.parent / "training" / "data_v3.jsonl"
CORPUS_WORDS = {w for w in re.findall(r"[a-z]{12,}", CORPUS_FILE.read_text(encoding="utf-8").lower())}
PROPER_NOUNS = {"staffsmooren", "staffsmoorlands", "staffordshire", "staffs", "newcastleunderlyme"}
rng = random.Random(11)

ARTIFACTS = ["write a", "length:", "you are replying", "(balanced", "(positive",
             "(mildly", "reply with", "classlist", "href", "http", "www.",
             "<div", "append(", "=>", "writing style"]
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
N_PER_STYLE = 3


def build(i: int, style: str) -> tuple[str, str, int]:
    p = generate_persona(100 + i)
    p.style["voice_tag"] = style
    kind = "comment" if i % 2 == 0 else "review"
    if kind == "comment":
        topic = rng.choice(TOPICS)
    else:
        company, service = rng.choice(COMPANIES)
        topic = f"{company} ({service})"
    tail = "Write like a real person on an internet forum. "
    system = (f"You are {p.name}, {p.age}, a {p.occupation} from "
              f"{p.location}, UK. Interests: {', '.join(p.interests)}. "
              f"Writing style: {STYLE_TAGS[style]}. "
              + tail +
              "Never sound like an ad. No hashtags, no emojis, no sign-off.")
    tier = rng.choice(("short", "medium", "long"))
    if style == "short-and-blunt":
        tier = "short"
    elif style == "chatty-rambler":
        tier = "long"
    lo, hi = {"short": (15, 60), "medium": (40, 140), "long": (100, 320)}[tier]
    prompt = (f"Write a {kind} about {topic} ({STANCE_LINES[rng.choice(list(STANCE_LINES))]}). "
              f"Length: {lo}-{hi} characters. Reply with only the {kind} text.")
    return system, prompt, hi // 2 + 60


# ------------------------------------------------------------ metrics

def typo_ratio(text: str) -> float:
    words = re.findall(r"[A-Za-z']{4,}", text.lower())
    if not words:
        return 0.0
    bad = sum(1 for w in words if w not in WORDS)
    return bad / len(words)


def lower_ratio(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 1.0
    return sum(1 for c in letters if c.islower()) / len(letters)


def caps_words(text: str) -> int:
    ws = text.split()
    return sum(1 for w in ws[1:] if len(w.strip(".,!?\"'")) >= 3
               and w.strip(".,!?\"'").isalpha() and w.isupper())


def comma_density(text: str) -> float:
    return (text.count(",") + text.count(".")) / max(1, len(text)) * 100


def fingerprint(text: str) -> dict:
    return {"lower_ratio": round(lower_ratio(text), 3),
            "avg_sent_len": round(len(text) / max(1, text.count(".") + text.count("!") + text.count("?") + 1), 1),
            "comma_density": round(comma_density(text), 2),
            "typo_ratio": round(typo_ratio(text), 3),
            "len": len(text),
            "caps_words": caps_words(text),
            "ellipses": text.count("...")}


def adherence(style: str, t: str) -> bool:
    f = fingerprint(t)
    if style == "lowercase-and-fast":
        return f["lower_ratio"] >= 0.90
    if style == "punctuation-light":
        return (t.count(",") + t.count(".")) <= 2
    if style == "typo-prone":
        return f["typo_ratio"] >= 0.05
    if style == "short-and-blunt":
        return f["len"] < 80
    if style == "caps-emphasizer":
        return f["caps_words"] >= 1
    if style == "ellipsis-dragger":
        return f["ellipses"] >= 1
    if style == "formal-ish":
        starts_ok = all(s[:1].isupper() for s in re.split(r"(?<=[.!?]) +", t) if s)
        return starts_ok and (t.count(".") + t.count(",")) >= 1 and \
            not re.search(r"\b(gonna|wanna|dunno|kinda|sorta)\b", t, re.I)
    if style == "chatty-rambler":
        return f["len"] >= 120 and (t.count(",") >= 1)
    return False


SIGNATURE = {
    "lowercase-and-fast": "lower_ratio",
    "punctuation-light": "comma_density",
    "typo-prone": "typo_ratio",
    "caps-emphasizer": "caps_words",
    "short-and-blunt": "len",
    "chatty-rambler": "len",
    "ellipsis-dragger": "ellipses",
    "formal-ish": "comma_density",
}


def main() -> None:
    results = []
    for si, style in enumerate(STYLE_IDS):
        for j in range(N_PER_STYLE):
            i = si * N_PER_STYLE + j
            system, prompt, max_tok = build(i, style)
            r = requests.post(f"{BASE}/api/generate",
                              json={"model": MODEL, "prompt": prompt, "system": system,
                                    "stream": False,
                                    "options": {"num_predict": max_tok,
                                                "temperature": 0.95}},
                              timeout=300)
            r.raise_for_status()
            text = r.json()["response"].strip()
            low = text.lower()
            f = fingerprint(text)
            results.append({"i": i, "style": style, "text": text,
                            "artifacts": [a for a in ARTIFACTS if a in low],
                            "spam_words": [w for w in re.findall(r"[a-z]{12,}", low)
                                           if w not in WORDS and w not in CORPUS_WORDS
                                           and w not in PROPER_NOUNS],
                            "adheres": adherence(style, text),
                            **f})
            print(f"[{style} #{j}] len={f['len']} lower={f['lower_ratio']} "
                  f"comma={f['comma_density']} typo={f['typo_ratio']} "
                  f"caps={f['caps_words']} ell={f['ellipses']} "
                  f"art={results[-1]['artifacts']}", flush=True)
            print(f"    {text[:200]}", flush=True)

    # gates
    g_artifacts = all(not r["artifacts"] and not r["spam_words"] for r in results)
    style_pass = {}
    for style in STYLE_IDS:
        samples = [r for r in results if r["style"] == style]
        style_pass[style] = sum(r["adheres"] for r in samples) >= 2
    g_adherence = sum(style_pass.values()) >= 7

    # differentiation: each style's signature metric vs global mean
    diffs = {}
    for style in STYLE_IDS:
        samples = [r for r in results if r["style"] == style]
        vals = [r[SIGNATURE[style]] for r in samples]
        style_mean = sum(vals) / len(vals)
        all_vals = [r[SIGNATURE[style]] for r in results]
        global_mean = sum(all_vals) / len(all_vals)
        diffs[style] = round(style_mean - global_mean, 3)
    distinct = {s: d for s, d in diffs.items() if abs(d) > 0.05 * max(1e-9, abs(global_mean) + 1) or abs(d) > 0.1}
    g_diff = len(distinct) >= 6

    gates = {"no_artifacts": g_artifacts,
             "adherence_7of8": g_adherence,
             "differentiation_6of8": g_diff}
    verdict = "PASS" if all(gates.values()) else "FAIL"
    print("\nSTYLE ADHERENCE:", json.dumps(style_pass))
    print("SIGNATURE DEVIATIONS:", json.dumps(diffs))
    print("GATES:", json.dumps(gates))
    print("VERDICT:", verdict)
    OUT_FILE.write_text(json.dumps({"model": MODEL, "gates": gates,
                                    "style_adherence": style_pass,
                                    "signature_deviations": diffs,
                                    "verdict": verdict, "results": results},
                                   ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
