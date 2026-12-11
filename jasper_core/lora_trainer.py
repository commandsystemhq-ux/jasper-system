"""
JASPER LoRA Fine-Tuning Factory (Unsloth QLoRA for Kaggle 2x T4)
================================================================
مهم جداً: قبل ما تشغل السكريبت ده لتدريب الموديل نفسه:
1. وقف سيرفر Ollama عشان نفضي الـ 32GB VRAM بتاعة الكارتين: pkill -f ollama
2. اتأكد إن عندك على الأقل 20-50 مثال موثق في logs/verified_dataset.jsonl
"""
import os, json, subprocess

def prepare_training_data(logs_dir="/kaggle/working/jasper/logs", out_path="/kaggle/working/jasper/logs/lora_train_ready.jsonl"):
    samples = []
    vfile = os.path.join(logs_dir, "verified_dataset.jsonl")
    if os.path.exists(vfile):
        for line in open(vfile, encoding="utf-8"):
            if line.strip():
                d = json.loads(line)
                samples.append({"messages": [{"role": "user", "content": d["instruction"]}, {"role": "assistant", "content": d["output"]}]})
    with open(out_path, "w", encoding="utf-8") as f:
        for s in samples:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    print(f"📦 جاهز للتدريب: {len(samples)} مثال موثق في {out_path}")
    return out_path, len(samples)

def run_unsloth_qlora(dataset_jsonl="/kaggle/working/jasper/logs/lora_train_ready.jsonl", output_dir="/kaggle/working/jasper/jasper_lora_adapter", max_steps=60):
    print("🛑 إيقاف Ollama لتفريغ الكارتين للتدريب...")
    subprocess.run("pkill -f ollama", shell=True)
    import torch
    from datasets import load_dataset
    from unsloth import FastLanguageModel
    from trl import SFTTrainer, SFTConfig

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name="unsloth/Qwen3.8-27B-unsloth-bnb-4bit",
        max_seq_length=2048,
        load_in_4bit=True,
        device_map="balanced",
    )
    model = FastLanguageModel.get_peft_model(
        model, r=16, lora_alpha=16, lora_dropout=0,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        use_gradient_checkpointing="unsloth",
    )
    ds = load_dataset("json", data_files=dataset_jsonl, split="train")
    def fmt(ex):
        return {"text": tokenizer.apply_chat_template(ex["messages"], tokenize=False, add_generation_prompt=False)}
    ds = ds.map(fmt)

    trainer = SFTTrainer(
        model=model, tokenizer=tokenizer, train_dataset=ds,
        dataset_text_field="text", max_seq_length=2048,
        args=SFTConfig(
            per_device_train_batch_size=1, gradient_accumulation_steps=4,
            warmup_steps=5, max_steps=max_steps, learning_rate=2e-4,
            fp16=not torch.cuda.is_bf16_supported(), bf16=torch.cuda.is_bf16_supported(),
            logging_steps=5, output_dir=output_dir, optim="adamw_8bit",
        ),
    )
    trainer.train()
    model.save_pretrained(output_dir)
    tokenizer.save_pretrained(output_dir)
    print(f"🎉 تم تدريب وحفظ LoRA Adapter الخاص بـ JASPER في: {output_dir}")
