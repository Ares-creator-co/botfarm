import torch
from unsloth import FastLanguageModel

model, tokenizer = FastLanguageModel.from_pretrained(
    model_name=r"C:\botfarm\training\out\adapter",
    max_seq_length=2048, load_in_4bit=True, torch_dtype=torch.float16)
FastLanguageModel.for_inference(model)
msgs = [{"role": "system", "content": "You are Sam, 34, a plumber from Leeds, UK. Write like a real person leaving an online review: short, casual, specific, imperfect punctuation fine."},
        {"role": "user", "content": "Write a review about Hartwell Plumbing (a local plumber) (positive but believable, not gushing). Length: 60-200 characters. Reply with only the review text."}]
prompt = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
print("PROMPT:", repr(prompt[:200]))
out = model.generate(**tokenizer(prompt, return_tensors="pt").to("cuda"),
                     max_new_tokens=120, temperature=0.9, do_sample=True,
                     repetition_penalty=1.1)
print("OUT:", tokenizer.decode(out[0][out.shape[1]-120:], skip_special_tokens=False))
