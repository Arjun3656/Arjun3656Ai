# plugins/kaggle_vision.py
# Drop this file into Mark LV's plugins/ folder.
# Uses mss (screen), opencv-python (webcam), Pillow, and requests — all included in requirements.txt.

import base64
from io import BytesIO
import cv2
import mss
import requests
from PIL import Image

# Paste your active Cloudflare tunnel URL from Kaggle here (no trailing slash)
KAGGLE_OLLAMA_URL = "https://huntington-mutual-exterior-conclusion.trycloudflare.com/"
VISION_MODEL = "qwen2.5vl:7b"

TOOL = {
    "name": "kaggle_vision",
    "description": (
        "Captures the user's screen or webcam and analyzes the image using a "
        "Kaggle-hosted Qwen2.5-VL vision model. Use this when the user asks "
        "what is on their screen, wants text or code read from the display, or "
        "wants the webcam to look at something."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "prompt": {
                "type": "STRING",
                "description": "What to look for or answer about the image.",
            },
            "source": {
                "type": "STRING",
                "enum": ["screen", "webcam"],
                "description": "Capture from 'screen' (default) or 'webcam'.",
            },
        },
        "required": ["prompt"],
    },
}


def _capture_image_b64(source: str = "screen") -> str:
    if source == "webcam":
        cap = cv2.VideoCapture(0)
        ret, frame = cap.read()
        cap.release()
        if not ret:
            raise RuntimeError("Could not capture frame from webcam.")
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(frame_rgb)
    else:
        with mss.MSS() as sct:
            monitor = sct.monitors[1]  # Primary monitor
            raw = sct.grab(monitor)
            img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

    # Resize so base64 upload over the Cloudflare tunnel stays fast
    img.thumbnail((1280, 1280))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def handler(params: dict, **_kwargs) -> str:
    prompt = params.get("prompt", "Describe what you see in detail.")
    source = params.get("source", "screen")

    url = KAGGLE_OLLAMA_URL.rstrip("/")
    if not url or "YOUR-TUNNEL-NAME" in url:
        return "Kaggle tunnel URL is not set yet in plugins/kaggle_vision.py."

    try:
        img_b64 = _capture_image_b64(source)
        resp = requests.post(
            f"{url}/api/chat",
            json={
                "model": VISION_MODEL,
                "messages": [
                    {
                        "role": "user",
                        "content": prompt,
                        "images": [img_b64],
                    }
                ],
                "stream": False,
            },
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("message", {}).get("content", "No description returned.")
    except Exception as e:
        return f"Kaggle vision error: {e}"


if __name__ == "__main__":
    # Quick standalone test before launching Mark LV
    print("Testing kaggle_vision on current screen...")
    print(handler({"prompt": "Briefly describe what is on the screen.", "source": "screen"}))
