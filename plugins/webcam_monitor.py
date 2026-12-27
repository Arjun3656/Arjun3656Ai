import base64
import threading
import time
from datetime import datetime
from io import BytesIO
import cv2
import requests
from PIL import Image

# Paste your active Cloudflare tunnel URL from Kaggle here (no trailing slash)
KAGGLE_OLLAMA_URL = "https://huntington-mutual-exterior-conclusion.trycloudflare.com"
VISION_MODEL = "qwen2.5vl:7b"

# How often to check the webcam (in seconds)
INTERVAL_SECONDS = 15
LOG_FILE = "work_monitor_log.txt"

PROMPT = (
    "You are a focus and work monitor. Briefly describe in 1-2 short sentences: "
    "1) Is the person present at the desk? "
    "2) What do they appear to be doing (working/studying, using phone, resting, or away)?"
)

# Shared state to control the monitor thread
_monitor_state = {"running": False, "thread": None}
_lock = threading.Lock()

def capture_webcam_b64() -> str:
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Could not open webcam.")

    # Let the camera warm up / adjust exposure for a few frames
    for _ in range(5):
        ret, frame = cap.read()
    cap.release()

    if not ret:
        raise RuntimeError("Could not read frame from webcam.")

    frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    img = Image.fromarray(frame_rgb)
    img.thumbnail((640, 640))

    buf = BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode("utf-8")

def analyze_frame(img_b64: str) -> str:
    resp = requests.post(
        f"{KAGGLE_OLLAMA_URL.rstrip('/')}/api/chat",
        json={
            "model": VISION_MODEL,
            "messages": [
                {
                    "role": "user",
                    "content": PROMPT,
                    "images": [img_b64],
                }
            ],
            "stream": False,
        },
        timeout=90,
    )
    resp.raise_for_status()
    return resp.json().get("message", {}).get("content", "No description.").strip()

def monitor_loop():
    with open(LOG_FILE, "a", encoding="utf-8") as log:
        log.write(f"\n--- Session started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ---\n")

    while _monitor_state["running"]:
        ts = datetime.now().strftime("%H:%M:%S")
        start = time.time()
        try:
            img_b64 = capture_webcam_b64()
            result = analyze_frame(img_b64)
            line = f"[{ts}] {result}"
        except Exception as e:
            line = f"[{ts}] Error: {e}"

        print(line)
        with open(LOG_FILE, "a", encoding="utf-8") as log:
            log.write(line + "\n")

        # Wait for the remaining interval time, checking for stop signal
        for _ in range(INTERVAL_SECONDS):
            if not _monitor_state["running"]:
                break
            time.sleep(1)

PLUGIN = {
    "name": "webcam_monitor",
    "description": (
        "Controls continuous webcam monitoring. Use 'start' to begin monitoring or 'stop' to halt it. "
        "e.g., 'start webcam monitoring', 'stop webcam monitoring'."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "'start' to begin, 'stop' to halt.",
                "enum": ["start", "stop"],
            },
        },
        "required": ["action"],
    },
}

def run(parameters: dict, player=None, session_memory=None) -> str:
    action = parameters.get("action")

    with _lock:
        if action == "start":
            if _monitor_state["running"]:
                return "Webcam monitoring is already running."
            _monitor_state["running"] = True
            _monitor_state["thread"] = threading.Thread(target=monitor_loop, daemon=True)
            _monitor_state["thread"].start()
            if player:
                player.write_log("JARVIS: Webcam monitoring started.")
            return "Webcam monitoring started."

        elif action == "stop":
            if not _monitor_state["running"]:
                return "Webcam monitoring is not currently running."
            _monitor_state["running"] = False
            # Thread will exit naturally in the next loop iteration
            if player:
                player.write_log("JARVIS: Webcam monitoring stopped.")
            return "Webcam monitoring stopped."

    return "Invalid action."
