import base64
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
    # Keep image small so tunnel upload + VLM inference stay fast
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


def main():
    print(f"Starting continuous webcam monitor (every {INTERVAL_SECONDS}s). Press Ctrl+C to stop.")
    with open(LOG_FILE, "a", encoding="utf-8") as log:
        log.write(f"\n--- Session started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ---\n")

    try:
        while True:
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

            # Wait for the remaining interval time
            elapsed = time.time() - start
            sleep_time = max(1.0, INTERVAL_SECONDS - elapsed)
            time.sleep(sleep_time)

    except KeyboardInterrupt:
        print(f"\nStopped. Log saved to {LOG_FILE}")


if __name__ == "__main__":
    main()