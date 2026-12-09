import subprocess
import sys
from pathlib import Path

import torch
from unsloth import FastLanguageModel

OUT_DIR = Path(r"C:\botfarm\training\out3")
MERGED = OUT_DIR / "merged"
LLAMA_CPP = Path(r"C:\Users\Admin\.unsloth\llama.cpp")

from transformers import AutoTokenizer

model, _ = FastLanguageModel.from_pretrained(
    model_name=str(OUT_DIR / "adapter"),
    max_seq_length=2048,
    load_in_4bit=True,
    torch_dtype=torch.float16,
)
tokenizer = AutoTokenizer.from_pretrained("unsloth/llama-3.1-8b-unsloth-bnb-4bit")
FastLanguageModel.for_inference(model)
model.save_pretrained_merged(str(MERGED), tokenizer, save_method="merged_16bit")
print("merged safetensors ->", MERGED, flush=True)

conv = list(LLAMA_CPP.rglob("convert_hf_to_gguf.py"))
print("converter:", conv, flush=True)
out_f16 = OUT_DIR / "gguf-f16_gguf" / "Llama-3.1-8B.F16.gguf"
out_f16.parent.mkdir(exist_ok=True)
subprocess.run([sys.executable, str(conv[0]), str(MERGED),
                "--outfile", str(out_f16), "--outtype", "f16"], check=True)
print("f16 gguf ->", out_f16, flush=True)

q = list(LLAMA_CPP.rglob("llama-quantize.exe"))
out_q4 = OUT_DIR / "gguf-q4_gguf" / "Llama-3.1-8B.Q4_K_M.gguf"
out_q4.parent.mkdir(exist_ok=True)
subprocess.run([str(q[0]), str(out_f16), str(out_q4), "q4_k_m"], check=True)
print("q4 gguf ->", out_q4, flush=True)
