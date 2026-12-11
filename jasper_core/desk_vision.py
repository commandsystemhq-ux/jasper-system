import os, json, base64, requests
import cv2
from ultralytics import YOLO

_yolo_model = None

def get_yolo():
    global _yolo_model
    if _yolo_model is None:
        print("👁️ جاري تحميل عين التعرف على الأجسام (YOLOv8n)...")
        _yolo_model = YOLO("/tmp/yolov8n.pt")
    return _yolo_model

def analyze_desk_frame(image_filename: str, question: str = "افحص الأدوات والقطع والأسلاك اللي في الصورة قدام أستاذ يوسف، وقوله لو في ملاحظة أو توصيلة محتاجة تعديل بالمصري.", speak_reply: bool = False) -> str:
    """
    عين المكتب:
    1) تكتشف الأجسام بالـ YOLOv8 وترسم عليها إطارات نيون بـ OpenCV وتحفظها في desk_annotated.jpg.
    2) تفحص التفاصيل الدقيقة (بوردات، أسلاك، بطاريات، لحام، أدوات) برؤية Qwen3.8-27B.
    3) لو speak_reply=True تنطق التوجيه بصوت Mohammed المصري!
    """
    ws = "/kaggle/working/jasper/workspace"
    img_path = image_filename if os.path.isabs(image_filename) else os.path.join(ws, image_filename)
    if not os.path.exists(img_path):
        return f"ERROR: الصورة غير موجودة: {img_path}"

    frame = cv2.imread(img_path)
    if frame is None:
        return "ERROR: تعذر قراءة الصورة بـ OpenCV."

    model = get_yolo()
    results = model.predict(frame, verbose=False, conf=0.25)
    detected = []
    annotated = frame.copy()

    for r in results:
        for box in r.boxes:
            cls_id = int(box.cls[0])
            label = model.names[cls_id]
            conf = float(box.conf[0])
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            detected.append({"object": label, "confidence": round(conf, 2), "box": [x1, y1, x2, y2]})
            cv2.rectangle(annotated, (x1, y1), (x2, y2), (255, 240, 0), 2)
            cv2.putText(annotated, f"{label} {conf:.2f}", (x1, max(18, y1 - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 170), 2)

    out_img = os.path.join(ws, "desk_annotated.jpg")
    cv2.imwrite(out_img, annotated)
    print(f"👁️ [YOLO + OpenCV رصدوا {len(detected)} عناصر] -> {out_img}")

    # فحص هندسي عميق عبر رؤية jasper-brain
    b64 = base64.b64encode(open(img_path, "rb").read()).decode("utf-8")
    vision_prompt = (
        f"أنت جاسبر، بتساعد أستاذ يوسف في ورشة العمل على مكتبه. "
        f"YOLO رصد في الصورة: {json.dumps(detected, ensure_ascii=False)}.\n"
        f"سؤال أستاذ يوسف: {question}\n"
        "دايماً خاطبه بـ 'أستاذ يوسف' واديله توجيه هندسي عملي وواضح بالمصري."
    )
    try:
        r = requests.post("http://127.0.0.1:11434/api/chat", json={
            "model": "jasper-brain",
            "messages": [{"role": "user", "content": vision_prompt, "images": [b64]}],
            "think": False, "stream": False, "options": {"num_ctx": 4096}
        }, timeout=90)
        guidance = r.json()["message"]["content"].strip()
    except Exception as e:
        guidance = f"تم رصد العناصر بـ OpenCV/YOLO ({len(detected)})، بس سيرفر Ollama مقفول حالياً: {e}"

    if speak_reply:
        try:
            import jasper_core.voice_engine as jvoice
            jvoice.speak_egyptian(guidance, os.path.join(ws, "desk_guidance.wav"))
        except Exception as e:
            print("⚠️ تعذر نطق التوجيه:", e)

    return json.dumps({
        "yolo_detections": detected,
        "annotated_image": "desk_annotated.jpg",
        "jasper_guidance": guidance
    }, ensure_ascii=False, indent=2)
