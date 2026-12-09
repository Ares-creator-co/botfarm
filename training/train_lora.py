"""QLoRA fine-tune of gemma-3-4b on UK-casual comment data (Unsloth).

Usage (see README.md):
    C:\\botfarm\\venv\\Scripts\\python.exe C:\\botfarm\\training\\train_lora.py
"""
from __future__ import annotations

from pathlib import Path

import torch

from datasets import load_dataset
from trl import SFTConfig, SFTTrainer
from unsloth import FastLanguageModel
from unsloth.chat_templates import standardize_data_formats

BASE_MODEL = "unsloth/llama-3.1-8b-unsloth-bnb-4bit"
DATA_PATH = Path(r"C:\botfarm\training\data_v2.jsonl")
OUT_DIR = Path(r"C:\botfarm\training\out2")
MAX_SEQ_LEN = 2048
LORA_RANK = 16
LORA_ALPHA = 16


def main() -> None:
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=BASE_MODEL,
        max_seq_length=MAX_SEQ_LEN,
        load_in_4bit=True,      # QLoRA: keeps ~6GB VRAM, fits 16GB card
        torch_dtype=torch.float16,
    )

    model = FastLanguageModel.get_peft_model(
        model,
        r=LORA_RANK,
        lora_alpha=LORA_ALPHA,
        lora_dropout=0.0,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                        "gate_proj", "up_proj", "down_proj"],
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=42,
    )

    chat_template = (
        "{% for message in messages %}"
        "{% set role = 'user' if message['role'] in ('user', 'system') else 'model' %}"
        "<start_of_turn>{{ role }}\n{{ message['content'] }}<end_of_turn>\n"
        "{% endfor %}"
        "{% if add_generation_prompt %}<start_of_turn>model\n{% endif %}"
    )
    if getattr(tokenizer, "chat_template", None) is None:
        tokenizer.chat_template = chat_template

    dataset = load_dataset("json", data_files=str(DATA_PATH), split="train")
    dataset = standardize_data_formats(dataset)  # -> {"messages": [...], ...}

    def to_text(example):
        return {"text": tokenizer.apply_chat_template(
            example["messages"], tokenize=False, add_generation_prompt=False)}

    dataset = dataset.map(to_text)

    trainer = SFTTrainer(
        model=model,
        processing_class=tokenizer,
        train_dataset=dataset,
        args=SFTConfig(
            dataset_text_field="text",
            per_device_train_batch_size=4,
            gradient_accumulation_steps=4,   # effective batch 16
            num_train_epochs=3,
            learning_rate=2e-4,
            lr_scheduler_type="cosine",
            bf16=False,
            fp16=False,
            warmup_steps=16,
            logging_steps=10,
            save_strategy="no",
            output_dir=str(OUT_DIR),
            optim="adamw_8bit",
            seed=42,
        ),
    )
    trainer.train()

    # Save the HF LoRA adapter (mergeable with PEFT/transformers later)
    adapter_dir = OUT_DIR / "adapter"
    model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))
    print(f"adapter saved -> {adapter_dir}")


if __name__ == "__main__":
    main()
