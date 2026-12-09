# botfarm vision layer

Screen-reading for the bots: detects clickable elements on a screenshot, then
matches a natural-language description to one of them via a small VLM.

## Stack (what actually runs here)

| Stage | Model | VRAM | Latency (RTX 5000) |
|---|---|---|---|
| Detect clickable regions | OmniParser-v2 `icon_detect` (YOLOv8-finetuned) via ultralytics | ~1 GB | 35–57 ms/frame warm |
| Match description → element | `qwen2.5vl:3b` via local Ollama | ~3 GB | ~2–2.5 s/call |

- Weights: `models/icon_detect_v2.pt` (from HF `microsoft/OmniParser-v2.0`,
  `icon_detect/model.pt`, MIT license).
- The VLM runs through the already-installed Ollama — no extra Python deps.
  `qwen2.5vl:3b` (~2.8 GB) coexists with the resident `ukcasual` model
  (total ~11 GB used of 16 GB). It uses `keep_alive: 10m`, so it unloads
  itself after use; call with `keep_alive: 0` if you want immediate unload.

## CLI usage

```powershell
# detect everything, JSON out
python vision\detect_elements.py data\shots\<shot>.png --out vision\out.json

# find + return coords for one element (writes annotated SoM image with --annotated)
python vision\detect_elements.py data\shots\<shot>.png --target "log in button" --annotated vision\out_annotated.png

# caption every detected element (slow: one VLM call per element)
python vision\detect_elements.py data\shots\<shot>.png --describe
```

Output JSON: `elements[] = {id, label, conf, bbox [x1,y1,x2,y2], center [cx,cy]}`
plus `target` (the matched element) when `--target` is given.

## Integration into BaseBot

`vision/integrate.py` provides `vision_click(page, description, selectors)`:

1. **DOM-first**: tries each CSS selector (4s visible-wait + click each). This
   stays the happy path — instant and exact when selectors are valid.
2. **Vision fallback**: if every selector fails (redesign, A/B test, locale
   variant), it screenshots the page via Playwright, runs the YOLO detector,
   annotates boxes with numbers (Set-of-Mark), asks `qwen2.5vl:3b` which box
   matches `description`, and clicks the box center with a humanized
   move→down→up (mouse curve + small dwell).

```python
from vision.integrate import vision_click

result = vision_click(
    self.page,
    "log in button",
    selectors=["a[href='/login']", "button:has-text('Log in')"],
)
# -> {"clicked": True, "method": "dom", "selector": "..."}
# -> {"clicked": True, "method": "vision", "bbox": [...], "conf": 0.8}
# -> {"clicked": False, "error": "..."}   never raises on selector miss
```

### Suggested BaseBot wiring

- Add to `bots/base.py`:
  `from vision.integrate import vision_click` and a thin wrapper
  `self.vision_click(description, *selectors)` that logs `method` + timing to
  the existing bot log, then calls `vision_click(self.page, ...)`.
- Replace fragile "hard" clicks (nav menus, cookie banners, UI-icon buttons
  that break on redesigns) with `vision_click`; keep structural forms
  (username/password inputs on old.reddit) on plain selectors.
- Optional verification before submit: run `vision_locate(page, description)`
  and confirm the intended element exists (conf > 0.3) before pressing submit.
- Load YOLO once per process (module-level singleton in `detect_elements.py`)
  — process start pays ~2.5 s model load once, then ~40 ms/frame.
- Keep `qwen2.5vl:3b` usage opportunistic: it shares VRAM with the farm's LLM;
  Ollama evicts/reloads automatically, `keep_alive: 10m` avoids thrash.

## Files

- `detect_elements.py` — CLI: screenshot → JSON elements (+SoM target matching)
- `integrate.py` — `vision_click(page, description, selectors)` for BaseBot
- `models/icon_detect_v2.pt` — OmniParser-v2 detector weights
- `out_detect.json` / `out_target.json` / `out_annotated.png` — sample outputs
