"""Cross-platform Seedance-compatible image-to-video task runner.

Reads configuration from environment variables (never stored in repo):
  - VIDEO_API_KEY: Bearer token for the video endpoint
  - VIDEO_API_BASE: Base URL (or pass --base), e.g. https://your-seedance-compatible-endpoint.example.com

Implements the 4-step v3 generation flow:
  1. POST /api/v3/files/uploads
  2. GET  /api/v3/files/{file_id}
  3. POST /api/v3/contents/generations/tasks
  4. Poll GET /api/v3/contents/generations/tasks/{task_id} and download video.mp4
"""
import argparse
import datetime
import json
import os
import re
import sys
import time
import requests


def make_logger(log_path):
    def log(msg):
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] {msg}"
        print(line)
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    return log


def main():
    ap = argparse.ArgumentParser(description="Submit and poll a Seedance-compatible image-to-video loop task.")
    ap.add_argument("--image", required=True, help="Master frame image path")
    ap.add_argument("--prompt", default=None, help="Inline motion prompt")
    ap.add_argument("--prompt-file", default=None, help="Path to UTF-8 text file containing motion prompt")
    ap.add_argument("--out-dir", required=True, help="Output directory for logs, payload.json, and video.mp4")
    ap.add_argument("--model", default="seedance-2.5", help="Video model name (default: seedance-2.5)")
    ap.add_argument("--resolution", default="480p", help="Output resolution (default: 480p)")
    ap.add_argument("--ratio", default="adaptive", help="Aspect ratio (default: adaptive)")
    ap.add_argument("--duration", type=int, default=5, help="Duration in seconds (default: 5)")
    ap.add_argument("--loop-frame", action="store_true", help="Send image as both first_frame and last_frame for a seamless loop")
    ap.add_argument("--base", default=None, help="API base URL (overrides VIDEO_API_BASE env var)")
    ap.add_argument("--poll-interval", type=int, default=10, help="Seconds between status polls (default: 10)")
    ap.add_argument("--timeout-minutes", type=float, default=20.0, help="Polling timeout in minutes (default: 20)")
    ap.add_argument("--dry-run", action="store_true", help="Write payload.json offline with placeholder URL and exit 0")
    a = ap.parse_args()

    if a.prompt_file:
        with open(a.prompt_file, encoding="utf-8") as fh:
            prompt = fh.read().strip()
    elif a.prompt:
        prompt = a.prompt.strip()
    else:
        sys.exit("Provide --prompt or --prompt-file")

    if not os.path.isfile(a.image):
        sys.exit(f"Image not found: {a.image}")

    base = (a.base or os.environ.get("VIDEO_API_BASE") or "").strip().rstrip("/")
    key = (os.environ.get("VIDEO_API_KEY") or "").strip()

    if not a.dry_run:
        if not base:
            sys.exit("VIDEO_API_BASE env var (or --base) is not set. Copy .env.example or export VIDEO_API_BASE.")
        if not key:
            sys.exit("VIDEO_API_KEY env var is not set. Copy .env.example or export VIDEO_API_KEY.")

    os.makedirs(a.out_dir, exist_ok=True)
    log = make_logger(os.path.join(a.out_dir, "log.txt"))

    if a.dry_run:
        img_url = "<uploaded_image_url>"
        log(f"DryRun mode: skipping upload of {a.image}")
    else:
        headers = {"Authorization": f"Bearer {key}"}
        log(f"Uploading {a.image}")
        with open(a.image, "rb") as fh:
            r_up = requests.post(
                f"{base}/api/v3/files/uploads",
                headers=headers,
                files={"file": (os.path.basename(a.image), fh)},
                timeout=180,
            )
        log(f"upload HTTP {r_up.status_code}: {r_up.text}")
        r_up.raise_for_status()
        file_id = r_up.json().get("id")
        if not file_id:
            raise RuntimeError("upload failed: missing id")

        r_file = requests.get(f"{base}/api/v3/files/{file_id}", headers=headers, timeout=180)
        log(f"file HTTP {r_file.status_code}: {r_file.text}")
        r_file.raise_for_status()
        img_url = r_file.json().get("url")
        if not img_url:
            raise RuntimeError("no url in file info")

    content = [{"type": "text", "text": prompt}]
    if a.loop_frame:
        content.append({"type": "image_url", "image_url": {"url": img_url}, "role": "first_frame"})
        content.append({"type": "image_url", "image_url": {"url": img_url}, "role": "last_frame"})
    else:
        content.append({"type": "image_url", "image_url": {"url": img_url}})

    payload_obj = {
        "model": a.model,
        "content": content,
        "duration": a.duration,
        "resolution": a.resolution,
        "watermark": False,
    }
    if a.ratio:
        payload_obj["ratio"] = a.ratio

    payload_file = os.path.join(a.out_dir, "payload.json")
    with open(payload_file, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload_obj, fh, ensure_ascii=False, indent=2)
    log(f"payload written to {payload_file}")

    if a.dry_run:
        log("DryRun: stop before task creation")
        return

    headers = {"Authorization": f"Bearer {key}"}
    r_create = requests.post(
        f"{base}/api/v3/contents/generations/tasks",
        headers={**headers, "Content-Type": "application/json"},
        json=payload_obj,
        timeout=180,
    )
    log(f"create HTTP {r_create.status_code}: {r_create.text}")
    r_create.raise_for_status()
    task_id = r_create.json().get("id")
    if not task_id:
        raise RuntimeError("task creation failed: missing id")
    with open(os.path.join(a.out_dir, "task_id.txt"), "w", encoding="utf-8") as fh:
        fh.write(str(task_id))

    start = time.time()
    last_json = None
    while True:
        time.sleep(a.poll_interval)
        r_poll = requests.get(f"{base}/api/v3/contents/generations/tasks/{task_id}", headers=headers, timeout=180)
        r_poll.raise_for_status()
        last_json = r_poll.json()
        status = last_json.get("status")
        log(f"status: {status}")
        if status == "succeeded":
            break
        if status in ("failed", "cancelled"):
            log(f"FAILED: {r_poll.text}")
            raise RuntimeError(f"task {status}")
        if (time.time() - start) / 60.0 > a.timeout_minutes:
            raise TimeoutError("video generation polling timed out")

    with open(os.path.join(a.out_dir, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(last_json, fh, ensure_ascii=False, indent=2)

    video_url = (last_json.get("content") or {}).get("video_url")
    if not video_url:
        m = re.search(r'https?://[^"]+\.mp4[^"]*', json.dumps(last_json))
        if m:
            video_url = m.group(0)
    if not video_url:
        raise RuntimeError("no video_url found in result")

    mp4_path = os.path.join(a.out_dir, "video.mp4")
    r_dl = requests.get(video_url, timeout=300)
    r_dl.raise_for_status()
    with open(mp4_path, "wb") as fh:
        fh.write(r_dl.content)
    log(f"Saved {mp4_path} ({os.path.getsize(mp4_path)} bytes)")


if __name__ == "__main__":
    main()
