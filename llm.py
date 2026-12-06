from __future__ import annotations

import abc

import requests

from config import settings


class LLM(abc.ABC):
    @abc.abstractmethod
    def complete(self, prompt: str, *, system: str | None = None,
                 max_tokens: int = 512, temperature: float = 0.8) -> str:
        ...


class OpenAICompatLLM(LLM):
    def __init__(self, base_url: str | None = None, api_key: str | None = None,
                 model: str | None = None) -> None:
        self.base_url = (base_url or settings.openai_base_url).rstrip("/")
        self.api_key = api_key or settings.openai_api_key
        self.model = model or settings.openai_model

    def complete(self, prompt: str, *, system: str | None = None,
                 max_tokens: int = 512, temperature: float = 0.8) -> str:
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        resp = requests.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model, "messages": messages,
                  "max_tokens": max_tokens, "temperature": temperature},
            timeout=120,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()


class OllamaLLM(LLM):
    def __init__(self, base_url: str | None = None, model: str | None = None) -> None:
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.model = model or settings.ollama_model

    def complete(self, prompt: str, *, system: str | None = None,
                 max_tokens: int = 512, temperature: float = 0.8) -> str:
        resp = requests.post(
            f"{self.base_url}/api/generate",
            json={"model": self.model, "prompt": prompt, "system": system or "",
                  "stream": False, "options": {"num_predict": max_tokens,
                                               "temperature": temperature}},
            timeout=300,
        )
        resp.raise_for_status()
        return resp.json()["response"].strip()


def get_llm(provider: str | None = None) -> LLM:
    provider = provider or settings.llm_provider
    if provider == "ollama":
        return OllamaLLM()
    return OpenAICompatLLM()


_LENGTHS = {"short": (15, 60), "medium": (40, 140), "long": (100, 320)}


def compose(persona, topic: str, *, kind: str = "comment", extra: str = "",
            stance: str = "neutral", rng=None) -> str:
    """Persona-conditioned generation: style prompt, temp 0.95, random length
    tier, then deliberate imperfection via humanize_text."""
    import random as _random

    from humanize import humanize_text

    rng = rng or _random.Random()
    tier = rng.choice(("short", "short", "medium", "medium", "long"))
    lo, hi = _LENGTHS[tier]
    stance_line = {"hype": "positive but believable, not gushing",
                   "trash": "mildly critical, fair-sounding",
                   "neutral": "balanced, uncertain"}[stance]
    system = (
        f"You are {persona.name}, {persona.age}, a {persona.occupation} from "
        f"{persona.location}, UK. Interests: {', '.join(persona.interests)}. "
        f"Writing style: {persona.style_prompt()}. "
        "Write like a real person on an internet forum. Never sound like an ad. "
        "No hashtags, no emojis, no sign-off."
    )
    prompt = (f"Write a {kind} about {topic} ({stance_line}). "
              f"{extra} Length: {lo}-{hi} characters. Reply with only the {kind} text.")
    llm = get_llm()
    raw = llm.complete(prompt, system=system, max_tokens=hi // 2 + 60,
                       temperature=0.95)
    return humanize_text(raw, persona, rng=rng)
