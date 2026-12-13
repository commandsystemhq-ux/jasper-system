"""
JASPER Gesture Recognition
MediaPipe Hands + FaceMesh + Iris + Pose
"""
import json
from pathlib import Path
from typing import Optional
import numpy as np

ROOT = Path("/home/ubuntu/jasper").resolve()
GESTURE_DIR = ROOT / "jasper_core" / "gestures"
GESTURE_DIR.mkdir(parents=True, exist_ok=True)


class GestureRecognizer:
    """
    Gesture recognition using MediaPipe Hands
    Supports: pinch, spread, thumbs_up, point, palm, fist, double_tap, glance
    """
    
    GESTURES = {
        "pinch": "امسك/لف",
        "spread": "زوم",
        "thumbs_up": "تنقل",
        "point": "اختار",
        "palm": "اترك",
        "fist": "Kill Switch",
        "double_tap": "تأكيد",
        "glance": "تحديد",
    }
    
    def __init__(self):
        self._mp_hands = None
        self._mp_face = None
        self._mp_iris = None
        self._mp_pose = None
        self._last_gesture = None
        self._gesture_history = []
    
    def _load_hands(self):
        if self._mp_hands is None:
            import mediapipe as mp
            self._mp_hands = mp.solutions.hands.Hands(
                static_image_mode=False,
                max_num_hands=2,
                min_detection_confidence=0.7,
                min_tracking_confidence=0.5
            )
    
    def _load_face(self):
        if self._mp_face is None:
            import mediapipe as mp
            self._mp_face = mp.solutions.face_mesh.FaceMesh(
                static_image_mode=False,
                max_num_faces=1,
                refine_landmarks=True,  # enables iris
                min_detection_confidence=0.5
            )
    
    def _load_pose(self):
        if self._mp_pose is None:
            import mediapipe as mp
            self._mp_pose = mp.solutions.pose.Pose(
                static_image_mode=False,
                model_complexity=1,
                min_detection_confidence=0.5
            )
    
    def detect_hand_gesture(self, landmarks: list) -> str:
        """
        Detect gesture from hand landmarks (21 points)
        landmarks: list of 21 (x, y, z) tuples
        """
        if not landmarks or len(landmarks) < 21:
            return "none"
        
        # Helper: distance between two points
        def dist(i, j):
            return np.sqrt(sum((landmarks[i][k] - landmarks[j][k]) ** 2 for k in range(3)))
        
        # Helper: angle at joint b formed by a-b-c
        def angle(a, b, c):
            ba = np.array(landmarks[a]) - np.array(landmarks[b])
            bc = np.array(landmarks[c]) - np.array(landmarks[b])
            cosine = np.dot(ba, bc) / (np.linalg.norm(ba) * np.linalg.norm(bc) + 1e-10)
            return np.arccos(np.clip(cosine, -1, 1)) * 180 / np.pi
        
        # Finger tips: thumb=4, index=8, middle=12, ring=16, pinky=20
        # Finger MCPs: thumb=2, index=5, middle=9, ring=13, pinky=17
        
        # Check if finger is extended (tip further from wrist than MCP)
        wrist = landmarks[0]
        def is_extended(finger_tip, finger_mcp):
            tip_dist = np.linalg.norm(np.array(landmarks[finger_tip]) - np.array(wrist))
            mcp_dist = np.linalg.norm(np.array(landmarks[finger_mcp]) - np.array(wrist))
            return tip_dist > mcp_dist * 1.1
        
        index_ext = is_extended(8, 5)
        middle_ext = is_extended(12, 9)
        ring_ext = is_extended(16, 13)
        pinky_ext = is_extended(20, 17)
        
        # Pinch: thumb tip close to index tip
        pinch_dist = dist(4, 8)
        if pinch_dist < 0.05:
            return "pinch"
        
        # Fist: all fingers curled
        if not index_ext and not middle_ext and not ring_ext and not pinky_ext:
            return "fist"
        
        # Palm: all fingers extended
        if index_ext and middle_ext and ring_ext and pinky_ext:
            return "palm"
        
        # Point: only index extended
        if index_ext and not middle_ext and not ring_ext and not pinky_ext:
            return "point"
        
        # Thumbs up: thumb extended, others curled
        thumb_tip = landmarks[4]
        thumb_mcp = landmarks[2]
        wrist_y = landmarks[0][1]
        if thumb_tip[1] < thumb_mcp[1] and not index_ext and not middle_ext:
            return "thumbs_up"
        
        # Spread: all fingers extended with wide spacing
        if index_ext and middle_ext and ring_ext and pinky_ext:
            spread = dist(8, 12) + dist(12, 16) + dist(16, 20)
            if spread > 0.3:
                return "spread"
        
        return "neutral"
    
    def detect_gaze(self, face_landmarks: list) -> dict:
        """
        Detect gaze direction from face mesh landmarks
        Returns: {direction: 'center'|'left'|'right'|'up'|'down', confidence: float}
        """
        if not face_landmarks or len(face_landmarks) < 468:
            return {"direction": "unknown", "confidence": 0}
        
        # Iris landmarks (with refine_landmarks=True)
        # Left iris: 468-472, Right iris: 473-477
        # Left eye center: 33 (outer), Right eye center: 263 (outer)
        
        # Simplified: use nose tip (1) and face center to estimate gaze
        nose = np.array(face_landmarks[1])
        face_center = np.array(face_landmarks[10])  # between eyes
        
        dx = nose[0] - face_center[0]
        dy = nose[1] - face_center[1]
        
        if abs(dx) < 0.02 and abs(dy) < 0.02:
            direction = "center"
        elif dx > 0.05:
            direction = "right"
        elif dx < -0.05:
            direction = "left"
        elif dy > 0.05:
            direction = "down"
        elif dy < -0.05:
            direction = "up"
        else:
            direction = "center"
        
        confidence = min(1.0, 1.0 - (abs(dx) + abs(dy)))
        return {"direction": direction, "confidence": round(confidence, 3)}
    
    def process_frame(self, image: np.ndarray) -> dict:
        """
        Process a single frame for all gesture types
        image: BGR numpy array (H, W, 3)
        """
        import cv2
        import mediapipe as mp
        
        result = {
            "hands": None,
            "face": None,
            "pose": None,
            "gesture": "none",
            "gaze": None
        }
        
        # Convert to RGB for MediaPipe
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        
        # Hand detection
        self._load_hands()
        hand_results = self._mp_hands.process(rgb)
        if hand_results.multi_hand_landmarks:
            hand_lms = hand_results.multi_hand_landmarks[0]
            landmarks = [(lm.x, lm.y, lm.z) for lm in hand_lms.landmark]
            result["hands"] = {
                "detected": True,
                "landmarks": landmarks,
                "handedness": hand_results.multi_handedness[0].classification[0].label
                if hand_results.multi_handedness else "unknown"
            }
            result["gesture"] = self.detect_hand_gesture(landmarks)
        else:
            result["hands"] = {"detected": False}
        
        # Face + Iris detection
        self._load_face()
        face_results = self._mp_face.process(rgb)
        if face_results.multi_face_landmarks:
            face_lms = face_results.multi_face_landmarks[0]
            landmarks = [(lm.x, lm.y, lm.z) for lm in face_lms.landmark]
            result["face"] = {
                "detected": True,
                "landmark_count": len(landmarks)
            }
            result["gaze"] = self.detect_gaze(landmarks)
        else:
            result["face"] = {"detected": False}
        
        # Pose detection
        self._load_pose()
        pose_results = self._mp_pose.process(rgb)
        if pose_results.pose_landmarks:
            pose_lms = pose_results.pose_landmarks
            result["pose"] = {
                "detected": True,
                "landmark_count": len(pose_lms.landmark)
            }
        
        # Update gesture history
        self._gesture_history.append({
            "gesture": result["gesture"],
            "ts": time.time()
        })
        self._gesture_history = self._gesture_history[-20:]
        
        # Detect double tap (two quick "point" gestures)
        if len(self._gesture_history) >= 2:
            last_two = self._gesture_history[-2:]
            if (last_two[0]["gesture"] == "point" and 
                last_two[1]["gesture"] == "point" and
                last_two[1]["ts"] - last_two[0]["ts"] < 0.3):
                result["gesture"] = "double_tap"
        
        return result
    
    def get_gesture_map(self) -> dict:
        """Get the gesture → action mapping"""
        return {
            "pinch": {"action": "grab_rotate", "ar": "امسك/لف", "en": "Grab/Rotate"},
            "spread": {"action": "zoom", "ar": "زوم", "en": "Zoom"},
            "thumbs_up": {"action": "navigate", "ar": "تنقل", "en": "Navigate"},
            "point": {"action": "select", "ar": "اختار", "en": "Select"},
            "palm": {"action": "release", "ar": "اترك", "en": "Release"},
            "fist": {"action": "kill_switch", "ar": "إيقاف فوري", "en": "Kill Switch"},
            "double_tap": {"action": "confirm", "ar": "تأكيد", "en": "Confirm"},
            "glance": {"action": "highlight", "ar": "تحديد", "en": "Highlight"},
        }


# ─── Singleton ─────────────────────────────────────────────────────────────────
_recognizer = GestureRecognizer()

def get_recognizer() -> GestureRecognizer:
    return _recognizer
