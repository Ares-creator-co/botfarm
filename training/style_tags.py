"""Fixed vocabulary of style descriptors for style-conditioned training.

Single source of truth: training/build_data_v3.py emits these strings in the
system prompt, personas.Persona.style_prompt() returns them at runtime, so the
exact same descriptor is seen at train and inference time.
"""
from __future__ import annotations

# style id -> exact descriptor string embedded as "Writing style: <desc>."
STYLE_TAGS: dict[str, str] = {
    "lowercase-and-fast": "types fast, everything in lowercase, barely any punctuation, casual speed",
    "punctuation-light": "stream of thought, almost no commas or full stops, long run-on lines",
    "typo-prone": "makes lots of typos, doubled and missing letters, never fixes them",
    "formal-ish": "proper punctuation and capital letters, longer full sentences, few contractions",
    "chatty-rambler": "long chatty messages, rambles with asides and trailing thoughts",
    "short-and-blunt": "very short blunt sentences, no filler words, straight to the point",
    "caps-emphasizer": "normal case but occasionally SHOUTS a word in CAPS for emphasis",
    "ellipsis-dragger": "uses a lot of ... and trails off mid-thought",
}

STYLE_IDS = list(STYLE_TAGS)

# voice assignment for the farm: persona name -> style id (live bots first three
# get visually distinct voices)
PERSONA_VOICE_OVERRIDES: dict[str, str] = {
    "Jacob Smith": "lowercase-and-fast",
    "Leo Hughes": "short-and-blunt",
    "Oscar Smith": "ellipsis-dragger",
}


def descriptor(style_id: str) -> str:
    return STYLE_TAGS.get(style_id, "")
