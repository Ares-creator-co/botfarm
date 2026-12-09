import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from detect_elements import MODEL_PATH, VLM_MODEL, annotate, b64, detect
import requests

OLLAMA_URL = "http://localhost:11434/api/generate"


def screenshot_page(page, out_path: Path) -> Path:
    page.screenshot(path=str(out_path), full_page=False)
    return out_path


def ask_vlm(prompt: str, image: Image.Image, timeout: int = 120) -> str:
    resp = requests.post(OLLAMA_URL, json={
        "model": VLM_MODEL,
        "prompt": prompt,
        "images": [b64(image)],
        "keep_alive": "10m",
        "stream": False,
        "options": {"temperature": 0.0, "num_predict": 200},
    }, timeout=timeout)
    resp.raise_for_status()
    return resp.json()["response"].strip()


def vision_locate(page, description: str, conf: float = 0.3, tmp: Path = None):
    tmp = tmp or Path("data/shots") / "vision_tmp.png"
    screenshot_page(page, tmp)
    img, elements, infer_ms = detect(tmp, conf)
    if not elements:
        return None, {"reason": "no elements detected", "detector_ms": infer_ms}
    annotated = annotate(img, elements)
    answer = ask_vlm(
        "This is a screenshot of a web page with numbered red boxes marking "
        "clickable elements. Which numbered box best matches this description: "
        f"\"{description}\"? Reply with ONLY the number.",
        annotated)
    digits = [c for c in answer if c.isdigit()]
    if not digits:
        return None, {"reason": f"vlm gave no number: {answer!r}", "detector_ms": infer_ms}
    el = next((e for e in elements if e["id"] == int(digits[0])), None)
    if not el:
        return None, {"reason": f"vlm id out of range: {answer!r}", "detector_ms": infer_ms}
    el["detector_ms"] = infer_ms
    el["vlm_answer"] = answer
    return el, None


def vision_click(page, description: str, selectors: list = None):
    """DOM-first click with vision fallback.

    selectors: list of CSS selectors to try in order. If all fail (or none
    given), fall back to the vision pipeline: screenshot -> YOLO element
    detection -> VLM picks the box matching `description` -> humanized click.
    Returns dict describing what happened, never raises for selector misses.
    """
    for sel in (selectors or []):
        try:
            loc = page.locator(sel).first
            loc.wait_for(state="visible", timeout=4000)
            loc.click(timeout=4000)
            return {"clicked": True, "method": "dom", "selector": sel}
        except Exception:
            continue

    try:
        el, err = vision_locate(page, description)
        if err:
            return {"clicked": False, "method": "vision", "error": err["reason"]}
        cx, cy = el["center"]
        page.mouse.move(cx, cy, steps=8)
        page.wait_for_timeout(200)
        page.mouse.down()
        page.wait_for_timeout(60)
        page.mouse.up()
        return {"clicked": True, "method": "vision", "bbox": el["bbox"],
                "conf": el["conf"], "detector_ms": el["detector_ms"]}
    except Exception as exc:
        return {"clicked": False, "method": "vision", "error": str(exc)}
