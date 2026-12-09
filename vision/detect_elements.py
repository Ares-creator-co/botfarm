import argparse
import base64
import json
import sys
import time
from pathlib import Path

import requests
import torch
from PIL import Image, ImageDraw, ImageFont
from ultralytics import YOLO

MODEL_PATH = Path(__file__).parent / "models" / "icon_detect_v2.pt"
OLLAMA_URL = "http://localhost:11434/api/generate"
VLM_MODEL = "qwen2.5vl:3b"


def detect(screenshot: Path, conf: float = 0.3):
    model = YOLO(str(MODEL_PATH))
    names = model.names
    img = Image.open(screenshot).convert("RGB")
    t0 = time.perf_counter()
    results = model.predict(source=img, conf=conf, imgsz=1280, verbose=False, device="cuda")
    infer_ms = (time.perf_counter() - t0) * 1000
    elements = []
    for r in results:
        for i, box in enumerate(r.boxes):
            x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
            elements.append({
                "id": i,
                "label": names.get(int(box.cls[0]), str(int(box.cls[0]))),
                "conf": round(float(box.conf[0]), 3),
                "bbox": [x1, y1, x2, y2],
                "center": [(x1 + x2) // 2, (y1 + y2) // 2],
            })
    return img, elements, infer_ms


def annotate(img: Image.Image, elements: list) -> Image.Image:
    canvas = img.copy()
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("arial.ttf", max(14, img.height // 60))
    except OSError:
        font = ImageFont.load_default()
    for el in elements:
        x1, y1, x2, y2 = el["bbox"]
        draw.rectangle([x1, y1, x2, y2], outline="red", width=3)
        draw.rectangle([x1, y1 - 18, x1 + 24, y1], fill="red")
        draw.text((x1 + 4, y1 - 16), str(el["id"]), fill="white", font=font)
    return canvas


def b64(img: Image.Image) -> str:
    import io
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def ollama_vlm(prompt: str, image: Image.Image, timeout: int = 120) -> str:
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


def describe_elements(elements: list, shot: Path):
    crops = []
    img = Image.open(shot).convert("RGB")
    for el in elements:
        x1, y1, x2, y2 = el["bbox"]
        crop = img.crop((x1, y1, x2, y2))
        if crop.width < 4 or crop.height < 4:
            crops.append("?")
            continue
        crops.append(ollama_vlm(
            "Identify this UI element in one short phrase (e.g. 'search box', "
            "'Log in button', 'Twitter icon'). Answer with the phrase only.",
            crop))
    return crops


def find_target(img: Image.Image, annotated: Image.Image, elements: list, description: str) -> dict:
    answer = ollama_vlm(
        "This is a screenshot of a web page with numbered red boxes marking "
        "clickable elements. Which numbered box best matches this description: "
        f"\"{description}\"? Reply with ONLY the number.",
        annotated)
    digits = [c for c in answer if c.isdigit()]
    if not digits:
        return {}
    el_id = int(digits[0])
    match = next((e for e in elements if e["id"] == el_id), None)
    if match:
        match["matched_by"] = f"vlm answered: {answer!r}"
    return match or {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("screenshot", type=Path)
    ap.add_argument("--conf", type=float, default=0.3)
    ap.add_argument("--target", help="natural-language description of element to click")
    ap.add_argument("--describe", action="store_true", help="VLM-caption every detected element")
    ap.add_argument("--out", type=Path, help="write JSON result here")
    ap.add_argument("--annotated", type=Path, help="write annotated SoM image here")
    args = ap.parse_args()

    t0 = time.perf_counter()
    img, elements, infer_ms = detect(args.screenshot, args.conf)
    result = {
        "screenshot": str(args.screenshot),
        "size": [img.width, img.height],
        "detector": "OmniParser-v2 icon_detect (YOLO)",
        "detector_ms": round(infer_ms, 1),
        "num_elements": len(elements),
        "elements": elements,
    }

    if args.target and elements:
        annotated = annotate(img, elements)
        if args.annotated:
            annotated.save(args.annotated)
        match = find_target(img, annotated, elements, args.target)
        result["target"] = match

    if args.describe:
        result["captions"] = describe_elements(elements, args.screenshot)

    result["total_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    text = json.dumps(result, indent=2)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    sys.exit(main())
