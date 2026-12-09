# botfarm LoRA training — UK-casual comment writer

Goal: teach a small local model to write human-like UK casual comments
(less punctuation, occasional typos, varied rhythm, persona-consistent) so
the botfarm can run its own fine-tuned model through the same `llm.py`
pipeline (Ollama / OpenAI-compatible).

## Chosen stack (and why)

**Unsloth + QLoRA on `unsloth/gemma-3-4b-pt`, natively on Windows 11.**

- Unsloth has first-class native Windows support (pip install, no WSL needed).
  It is ~2x faster and much more memory-efficient than vanilla torch+peft,
  which matters on the 16GB Quadro RTX 5000 while other apps are running.
- QLoRA (4-bit) keeps the base model at ~4-6GB VRAM; LoRA r=16 trains fast
  and is plenty for a style-adaptation task (not a knowledge task).
- gemma-3-4b chosen because the current botfarm model is gemma3:27b — same
  family, similar "voice", and it runs fast in Ollama even on this GPU.
- Alternatives considered: `llama-3.1-8b` (slower, more VRAM, no benefit for
  style), `qwen2.5-7b` (worse UK-casual prior), axolotl (Linux/WSL2 only,
  heavier setup). If gemma-3-4b quality disappoints, swap
  `BASE_MODEL` to `unsloth/llama-3.1-8b-unsloth-bnb-4bit` — the script
  needs no other changes.

## Setup (one-time)

```powershell
# 1. Free the GPU — the 27b model must be unloaded (it fills 15.8/16.4GB VRAM)
ollama stop gemma3:27b

# 2. Install training deps into the existing venv (CUDA 12.4 build)
C:\botfarm\venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cu124
C:\botfarm\venv\Scripts\python.exe -m pip install "unsloth[zsl]"  # installs unsloth + trl + peft + bitsandbytes
C:\botfarm\venv\Scripts\python.exe -m pip install datasets protobuf
```

Note: if `bitsandbytes` complains on Windows, install
`bitsandbytes-windows` / `pip install bitsandbytes>=0.43` (0.43+ ships
Windows wheels). If Unsloth gives you trouble at all, WSL2 with the same
commands is a drop-in fallback.

## Data

`data.jsonl` (already generated, 600 examples): one JSON object per line,

```json
{"messages": [
  {"role": "system",    "content": "You are <name>, <age>, a <job> from <town>, UK. ..."},
  {"role": "user",      "content": "Write a comment about <topic> (<stance>). Length: X-Y characters. ..."},
  {"role": "assistant", "content": "the comment text"}
]}
```

- System/user prompts are generated **exactly like `llm.compose()`** (same
  persona vocab from `personas.py`, same stance lines, same length-tier
  pattern) so the fine-tuned model slots into the existing pipeline with no
  prompt changes.
- 600 real human comments harvested from UK city subreddits
  (r/manchester, r/newcastle, r/sheffield — pushshift dumps, because
  reddit.com/.json 403s from this IP). Raw sources kept in `raw/`.
- Botfarm self-distillation: drop `generated.jsonl` next to this folder
  (`{"text": ..., "topic": ...}` per line) and re-run
  `build_data.py 600` to mix in botfarm output passed through
  `humanize.py`'s typo-injection (`humanize_text`) — the model then learns
  the deliberate-imperfection layer too, and you can eventually skip it.

Rebuild data: `C:\botfarm\venv\Scripts\python.exe C:\botfarm\training\build_data.py 600`

## Train

```powershell
C:\botfarm\venv\Scripts\python.exe C:\botfarm\training\train_lora.py
```

~600 examples x 3 epochs, batch 4 x grad-accum 4: a few minutes on the
RTX 5000. Adapter is saved to `C:\botfarm\training\out\adapter`.

## Merge + export to GGUF + import into Ollama

```powershell
# 1. Merge adapter into full weights and export GGUF (adds quantized save)
C:\botfarm\venv\Scripts\python.exe -c ^
  "import sys; sys.path.insert(0, r'C:\botfarm\training'); exec(open(r'C:\botfarm\training\export_gguf.py').read())"
```

(`export_gguf.py` reloads the base model + adapter, saves merged f16 GGUF,
then Q4_K_M.)

```powershell
# 2. Create the Ollama model (Modelfile mirrors compose()'s system prompt)
cd C:\botfarm\training\out
ollama create ukcasual -f Modelfile
ollama run ukcasual "Write a comment about British trains (balanced, uncertain). Length: 40-140 characters."
```

`Modelfile` sets the same persona-neutral system prompt and 0.95 temperature
as `llm.py`. Then point `settings.ollama_model = "ukcasual"` (or
`ollama_model` config) at it and `llm.py` works unchanged — you can delete
the `humanize_text` call in `compose()` later since typos are baked in.

## Files

- `build_data.py` — harvests real UK comments (zst pushshift dumps in `raw/`)
  + botfarm outputs, formats JSONL aligned with `llm.compose()`
- `train_lora.py` — Unsloth QLoRA training (r=16, 4-bit, gemma-3-4b)
- `data.jsonl` — 600 training examples (ready now)
- `raw/` — downloaded pushshift zst source dumps
