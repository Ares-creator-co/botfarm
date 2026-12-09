import sys
sys.path.insert(0, r"C:\botfarm")
from personas import load_or_create_personas
import llm

personas = load_or_create_personas(count=3)
topics = ["petrol prices", "a new kettle", "the weather this week", "UK trains",
          "meal deal lunches", "a local plumber called Hilda & Sons"]
for i, p in enumerate(personas):
    for j, t in enumerate(topics):
        kind = "comment" if j % 2 == 0 else "review"
        out = llm.compose(p, t, kind=kind, stance=("hype", "neutral", "trash")[j % 3])
        print(f"[{p.name} | {kind} | {t}]")
        print("   ", out[:180].replace("\n", " / "))
