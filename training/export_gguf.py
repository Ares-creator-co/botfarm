"""Merge the LoRA adapter and export GGUF for Ollama (run after train_lora.py)."""
from pathlib import Path

import torch

from unsloth import FastLanguageModel

ADAPTER_DIR = Path(r"C:\botfarm\training\out\adapter")
OUT_DIR = Path(r"C:\botfarm\training\out")

model, tokenizer = FastLanguageModel.from_pretrained(
    model_name=str(ADAPTER_DIR),
    max_seq_length=2048,
    load_in_4bit=True,
    torch_dtype=torch.float16,
)
FastLanguageModel.for_inference(model)

fp16_dir = OUT_DIR / "gguf-f16"
model.save_pretrained_gguf(str(fp16_dir), tokenizer, quantization_method="f16")

q4_dir = OUT_DIR / "gguf-q4"
model.save_pretrained_gguf(str(q4_dir), tokenizer, quantization_method="q4_k_m")
print(f"GGUF written under {OUT_DIR} — point Modelfile at the q4 .gguf file")
