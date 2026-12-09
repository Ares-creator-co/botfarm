import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
load_dotenv(BASE_DIR / ".env")


@dataclass
class Settings:
    octo_api_token: str = ""
    byteful_proxy_key: str = ""
    capsolver_api_key: str = ""
    captcha_provider: str = "capsolver"

    octo_base_url: str = "https://app.octobrowser.net/api/v2/automation"
    octo_local_url: str = "http://localhost:58888"
    octo_rate_limit_rpm: int = 50

    profile_count: int = 30
    gmail_mode: str = "imap"
    action_interval_min_s: int = 300
    action_interval_max_s: int = 3600
    max_concurrent_bots: int = 6
    max_concurrent_browsers: int = 6
    gate_timeout_s: float = 900.0
    demo_uuids: list[str] = field(default_factory=list)

    llm_provider: str = "ollama"
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "ukcasual"

    proxy_file: Path = DATA_DIR / "proxies.txt"
    personas_file: Path = DATA_DIR / "personas.json"
    campaigns_file: Path = DATA_DIR / "campaigns.json"

    reddit_login_url: str = "https://www.reddit.com/login"
    trustpilot_url: str = "https://www.trustpilot.com"
    google_reviews_url: str = "https://www.google.com/maps"

    sites: list[str] = field(default_factory=lambda: ["reddit", "trustpilot", "google_reviews"])

    def __post_init__(self) -> None:
        env = os.environ
        self.octo_api_token = env.get("OCTO_API_TOKEN", self.octo_api_token)
        self.byteful_proxy_key = env.get("BYTEFUL_PROXY_KEY", self.byteful_proxy_key)
        self.capsolver_api_key = env.get("CAPSOLVER_API_KEY", self.capsolver_api_key)
        self.captcha_provider = env.get("CAPTCHA_PROVIDER", self.captcha_provider)
        self.llm_provider = env.get("LLM_PROVIDER", self.llm_provider)
        self.openai_base_url = env.get("OPENAI_BASE_URL", self.openai_base_url)
        self.openai_api_key = env.get("OPENAI_API_KEY", self.openai_api_key)
        self.openai_model = env.get("OPENAI_MODEL", self.openai_model)
        self.ollama_base_url = env.get("OLLAMA_BASE_URL", self.ollama_base_url)
        self.ollama_model = env.get("OLLAMA_MODEL", self.ollama_model)
        self.profile_count = int(env.get("PROFILE_COUNT", self.profile_count))
        self.gmail_mode = env.get("GMAIL_MODE", self.gmail_mode)
        self.max_concurrent_browsers = int(
            env.get("MAX_CONCURRENT_BROWSERS", self.max_concurrent_browsers))
        self.gate_timeout_s = float(env.get("GATE_TIMEOUT_S", self.gate_timeout_s))
        raw_demo = env.get("DEMO_UUIDS", "")
        self.demo_uuids = [u.strip() for u in raw_demo.split(",") if u.strip()]


settings = Settings()

DATA_DIR.mkdir(exist_ok=True)
