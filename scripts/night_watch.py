import json
import subprocess
import time
from pathlib import Path

import urllib.request
import urllib.error

LOG = Path(r"C:\botfarm\data\night_watch.log")
VENV = r"C:\botfarm\venv\Scripts\python.exe"


def log(msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} | {msg}"
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def http_ok(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return r.status == 200
    except Exception:
        return False


def python_procs() -> list[str]:
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-CimInstance Win32_Process -Filter \"name='python.exe'\" | "
         "Select-Object -ExpandProperty CommandLine"],
        capture_output=True, text=True, timeout=60).stdout
    return [ln.strip() for ln in out.splitlines() if "python" in ln.lower()]


def running(fragment: str) -> bool:
    return any(fragment in c for c in python_procs())


def start(args: list[str]) -> None:
    subprocess.Popen([VENV] + args, cwd=r"C:\botfarm",
                     creationflags=0x00000008)  # DETACHED_PROCESS


def current_model() -> str:
    import sys
    sys.path.insert(0, r"C:\botfarm")
    from config import settings
    if settings.llm_provider == "ollama":
        return settings.ollama_model
    return settings.openai_model


def ensure_ollama_warm() -> None:
    model = current_model()
    try:
        ps = subprocess.run(["ollama", "ps"], capture_output=True, text=True,
                            timeout=30).stdout
        if model not in ps:
            log(f"ollama model cold - warming {model} with tiny generate")
            subprocess.run(
                ["ollama", "run", model, "say hi"],
                capture_output=True, text=True, timeout=300)
    except Exception as e:
        log(f"ollama check fail: {e}")


def cycle() -> None:
    issues = []
    if not http_ok("http://localhost:8000/api/stats"):
        issues.append("server down")
    procs = python_procs()
    if not running("uvicorn"):
        issues.append("uvicorn missing")
        start(["-m", "uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"])
    if not running("farm_loop"):
        issues.append("farm_loop missing")
        start([r"C:\botfarm\scripts\farm_loop.py"])
    if not running("demo_loop"):
        issues.append("demo_loop missing")
        start(["-u", r"C:\botfarm\scripts\demo_loop.py"])
    ensure_ollama_warm()
    log(("HEAL: " + ", ".join(issues)) if issues else "ok")


def main() -> None:
    log("night_watch started")
    while True:
        try:
            cycle()
        except Exception as e:
            log(f"cycle error: {e}")
        time.sleep(600)


if __name__ == "__main__":
    main()
