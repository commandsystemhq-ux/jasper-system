"""
JASPER Advanced Laptop Vision Suite (تشتغل على لابتوبك HP بكاميرته المدمجة)
1. اكتب في الهوا (Air Writing باصبع السبابة)
2. نبضك من وشك بدون تلامس (Contactless rPPG Heart Rate)
3. القياس الافتراضي للبدلة (AR Virtual Measure عبر Pose)
"""
import cv2, time
import numpy as np
import mediapipe as mp

def run_air_writing():
    """1. اكتب في الهوا: تتبع صباع السبابة ورسم خطوط هولوجرامية في الهواء"""
    cap = cv2.VideoCapture(0)
    mp_hands = mp.solutions.hands
    hands = mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.7)
    canvas = None
    prev_pt = None

    print("🖐️ اكتب في الهوا شغال! (ارفع صباع السبابة وارسم، اضغط c للمسح، q للخروج)")
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret: break
        frame = cv2.flip(frame, 1)
        if canvas is None: canvas = np.zeros_like(frame)

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        res = hands.process(rgb)

        if res.multi_hand_landmarks:
            lm = res.multi_hand_landmarks[0].landmark
            h, w, _ = frame.shape
            ix, iy = int(lm[8].x * w), int(lm[8].y * h)
            # لو صباع السبابة مرفوع أعلى من المفصل
            if lm[8].y < lm[6].y:
                if prev_pt is not None:
                    cv2.line(canvas, prev_pt, (ix, iy), (0, 230, 255), 4) # خط هولوجرام سماوي
                prev_pt = (ix, iy)
            else:
                prev_pt = None
        else:
            prev_pt = None

        combo = cv2.addWeighted(frame, 0.7, canvas, 0.9, 0)
        cv2.imshow("JASPER Air Writing Canvas", combo)
        k = cv2.waitKey(1) & 0xFF
        if k == ord('q'): break
        elif k == ord('c'): canvas = np.zeros_like(frame)

    cap.release()
    cv2.destroyAllWindows()

def run_rppg_heart_rate():
    """2. نبضك من وشك: قياس معدل ضربات القلب بدون تلامس من تغيرات لون الوجه بالمللي ثانية"""
    cap = cv2.VideoCapture(0)
    mp_face = mp.solutions.face_detection
    face_detect = mp_face.FaceDetection(min_detection_confidence=0.7)
    green_signals = []
    fps = 30.0

    print("❤️ كاشف النبض من الوجه شغال! بص للكاميرا بثبات لمدة 10 ثواني...")
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret: break
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        res = face_detect.process(rgb)

        bpm_text = "Analyzing..."
        if res.detections:
            box = res.detections[0].location_data.relative_bounding_box
            h, w, _ = frame.shape
            fx, fy, fw, fh = int(box.xmin * w), int(box.ymin * h), int(box.width * w), int(box.height * h)
            # منطقة الجبهة (Forehead ROI)
            forehead = frame[max(0, fy):max(0, fy + fh // 3), max(0, fx + fw // 4):max(0, fx + 3 * fw // 4)]
            if forehead.size > 0:
                avg_green = np.mean(forehead[:, :, 1])
                green_signals.append(avg_green)
                if len(green_signals) > int(fps * 8):
                    green_signals.pop(0)
                    sig = np.array(green_signals) - np.mean(green_signals)
                    fft = np.abs(np.fft.rfft(sig))
                    freqs = np.fft.rfftfreq(len(sig), d=1.0/fps)
                    valid = (freqs >= 0.8) & (freqs <= 2.5) # نبض طبيعي بين 48 و 150 BPM
                    if np.any(valid):
                        peak_freq = freqs[valid][np.argmax(fft[valid])]
                        bpm_text = f"Pulse: {int(peak_freq * 60)} BPM"

            cv2.rectangle(frame, (fx, fy), (fx + fw, fy + fh), (0, 255, 0), 2)
            cv2.putText(frame, bpm_text, (fx, max(30, fy - 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)

        cv2.imshow("JASPER Contactless rPPG Pulse Monitor", frame)
        if cv2.waitKey(1) & ord('q') == 0xFF: break

    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    print("اختر الوضع: 1 للكتابة في الهوا | 2 لقياس النبض من الوجه")
