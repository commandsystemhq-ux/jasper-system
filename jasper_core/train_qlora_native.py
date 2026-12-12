import os, json, gc, torch
from torch.utils.data import DataLoader

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"

import transformers.modeling_utils
transformers.modeling_utils.caching_allocator_warmup = lambda *args, **kwargs: None

from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import LoraConfig, get_peft_model
import bitsandbytes as bnb

MODEL_ID = "unsloth/Qwen3.8-27B-unsloth-bnb-4bit"
OUT_DIR = "/kaggle/working/jasper/jasper_lora_adapter"
DATA_FILE = "/kaggle/working/jasper/logs/lora_train_ready.jsonl"
LOGS_DIR = "/kaggle/working/jasper/logs"

print(f"🔥 الكروت المتاحة: {torch.cuda.device_count()} x {torch.cuda.get_device_name(0)}")

tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
if tokenizer.pad_token is None:
    tokenizer.pad_token = tokenizer.eos_token

# 25.0 GiB total VRAM limit -> 100% on GPUs, ZERO CPU dispatch, with 3GB+ headroom!
print("⬇️ جاري تحميل وتوزيع الموديل (11.5GB على كارت 0 و 13.5GB على كارت 1)...")
model = AutoModelForCausalLM.from_pretrained(
    MODEL_ID,
    device_map="auto",
    max_memory={0: "11.5GiB", 1: "13.5GiB"},
    dtype=torch.float16,
    low_cpu_mem_usage=True,
)

model.config.use_cache = False
model.enable_input_require_grads()
model.gradient_checkpointing_enable()

lora_cfg = LoraConfig(
    r=8, lora_alpha=16, lora_dropout=0.05, bias="none", task_type="CAUSAL_LM",
    target_modules=["q_proj", "v_proj"]
)
model = get_peft_model(model, lora_cfg)
model.print_trainable_parameters()

raw_samples = [json.loads(line)["text"] for line in open(DATA_FILE, encoding="utf-8") if line.strip()]
tokenized = []
for s in raw_samples:
    enc = tokenizer(s, truncation=True, max_length=384, padding="max_length", return_tensors="pt")
    input_ids = enc["input_ids"][0]
    labels = input_ids.clone()
    labels[labels == tokenizer.pad_token_id] = -100
    tokenized.append({"input_ids": input_ids, "attention_mask": enc["attention_mask"][0], "labels": labels})

loader = DataLoader(tokenized, batch_size=1, shuffle=True)
trainable_params = [p for p in model.parameters() if p.requires_grad]
optimizer = bnb.optim.PagedAdamW8bit(trainable_params, lr=2e-4)

print("🚀 بدء تدريب عقل JASPER المخصص بـ Native PyTorch الآن...")
model.train()
total_loss = 0.0
steps = 15
data_iter = iter(loader)

for step in range(1, steps + 1):
    try:
        batch = next(data_iter)
    except StopIteration:
        data_iter = iter(loader)
        batch = next(data_iter)

    device = next(model.parameters()).device
    input_ids = batch["input_ids"].to(device)
    attention_mask = batch["attention_mask"].to(device)
    labels = batch["labels"].to(device)

    outputs = model(input_ids=input_ids, attention_mask=attention_mask, labels=labels)
    loss = outputs.loss
    loss.backward()

    optimizer.step()
    optimizer.zero_grad()

    loss_val = float(loss.item())
    total_loss += loss_val
    if step % 3 == 0 or step == steps:
        print(f"   ⚡ [خطوة {step}/{steps}] Loss: {loss_val:.4f}")

os.makedirs(OUT_DIR, exist_ok=True)
model.save_pretrained(OUT_DIR)
tokenizer.save_pretrained(OUT_DIR)

avg_loss = round(total_loss / steps, 4)
metrics = {"final_loss": avg_loss, "steps": steps, "engine": "Native PyTorch PagedAdamW8bit"}
open(f"{LOGS_DIR}/lora_training_report.json", "w", encoding="utf-8").write(json.dumps(metrics, indent=2))

print("\n🎉👑 مبرووووووووووك يا يوسف!! تم تدريب وحفظ عقل JASPER المخصص بنجاح تام!")
print(f"📁 مكان الحفظ: {OUT_DIR}")
print(f"📊 التقرير: {metrics}")
