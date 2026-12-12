import os, json, gc, torch

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"

# 1. التعطيل السحري لدالة الـ Warmup اللي كانت بتطلب 7.22 GB زيادة في transformers!
import transformers.modeling_utils
transformers.modeling_utils.caching_allocator_warmup = lambda *args, **kwargs: None

from datasets import load_dataset
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import LoraConfig, get_peft_model
from trl import SFTTrainer, SFTConfig

MODEL_ID = "unsloth/Qwen3.8-27B-unsloth-bnb-4bit"
OUT_DIR = "/kaggle/working/jasper/jasper_lora_adapter"
DATA_FILE = "/kaggle/working/jasper/logs/lora_train_ready.jsonl"

print(f"🔥 الكروت المتاحة: {torch.cuda.device_count()} x {torch.cuda.get_device_name(0)}")

tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
if tokenizer.pad_token is None:
    tokenizer.pad_token = tokenizer.eos_token

print("⬇️ جاري تحميل أوزان 4-bit وتوزيعها التلقائي المتوازن على الكارتين...")
# الموديل مبني 4-bit أصلاً فنحمله بـ device_map="auto" بدون أي Warmup إضافي
model = AutoModelForCausalLM.from_pretrained(
    MODEL_ID,
    device_map="auto",
    torch_dtype=torch.float16,
    low_cpu_mem_usage=True,
)

model.config.use_cache = False
model.gradient_checkpointing_enable()

# LoRA خفيف وسريع ومركز على طبقات الانتباه (q, v)
lora_cfg = LoraConfig(
    r=8, lora_alpha=16, lora_dropout=0.05, bias="none", task_type="CAUSAL_LM",
    target_modules=["q_proj", "v_proj"]
)
model = get_peft_model(model, lora_cfg)
model.print_trainable_parameters()

ds = load_dataset("json", data_files=DATA_FILE, split="train")

sft_cfg = SFTConfig(
    output_dir=OUT_DIR,
    per_device_train_batch_size=1,
    gradient_accumulation_steps=4,
    warmup_steps=2,
    max_steps=15,
    learning_rate=2e-4,
    fp16=True,
    logging_steps=2,
    save_strategy="no",
    optim="paged_adamw_8bit",
    dataset_text_field="text",
    max_length=384,
)

trainer = SFTTrainer(model=model, tokenizer=tokenizer, train_dataset=ds, args=sft_cfg)
print("🚀 بدء تدريب عقل JASPER المخصص (QLoRA) الآن...")
res = trainer.train()

model.save_pretrained(OUT_DIR)
tokenizer.save_pretrained(OUT_DIR)

metrics = {"training_loss": float(res.training_loss), "steps": 15}
open("/kaggle/working/jasper/logs/lora_training_report.json", "w", encoding="utf-8").write(json.dumps(metrics, indent=2))
print("🎉👑 مبرووووووووووك يا يوسف! تم تدريب وحفظ عقل JASPER المخصص في:", OUT_DIR)
print("📊 نتيجة التدريب:", metrics)
