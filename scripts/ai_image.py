"""Provider-agnostic OpenAI-compatible image generation/editing helper.

Reads configuration from environment variables (never stored in repo):
  - IMAGE_API_KEY: Bearer token for the image endpoint
  - IMAGE_API_BASE: Base URL (or pass --base), e.g. https://api.openai.com

Usage:
  python scripts/ai_image.py --check-models [--dry-run]
  python scripts/ai_image.py --prompt-file prompt.txt --out out.png [--ref ref1.png] \
      [--model gpt-image-1] [--size 1024x1024] [--quality medium] [--background opaque] [--dry-run]
"""
import argparse
import base64
import io
import json
import os
import sys
import time
import requests
from PIL import Image


def load_env_value(name):
    """Read env var from process environment first, falling back to Windows User/Machine registry."""
    val = (os.environ.get(name) or "").strip()
    if val:
        return val
    if sys.platform == "win32":
        import winreg
        for root_key, sub in (
            (winreg.HKEY_CURRENT_USER, r"Environment"),
            (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
        ):
            try:
                with winreg.OpenKey(root_key, sub) as k:
                    raw, _ = winreg.QueryValueEx(k, name)
                    if raw and str(raw).strip():
                        return str(raw).strip()
            except OSError:
                pass
    return ""


def main():
    ap = argparse.ArgumentParser(description="Generate or edit images via an OpenAI-compatible /v1/images endpoint.")
    ap.add_argument("--prompt", default=None, help="Inline prompt text")
    ap.add_argument("--prompt-file", default=None, help="Path to UTF-8 text file containing the prompt")
    ap.add_argument("--ref", action="append", default=[], help="Reference image path for /v1/images/edits (repeatable)")
    ap.add_argument("--out", default=None, help="Output PNG path")
    ap.add_argument("--model", default="gpt-image-1", help="Model name (default: gpt-image-1)")
    ap.add_argument("--size", default="1024x1024", help="Output image size (default: 1024x1024)")
    ap.add_argument("--quality", default="medium", help="Generation quality (default: medium)")
    ap.add_argument("--background", default="opaque", help="Background mode: opaque or transparent (default: opaque)")
    ap.add_argument("--base", default=None, help="API base URL (overrides IMAGE_API_BASE env var)")
    ap.add_argument("--check-models", action="store_true", help="Query GET /v1/models to verify image models are enabled on the active key, then exit")
    ap.add_argument("--dry-run", action="store_true", help="Print resolved request summary without making network calls")
    a = ap.parse_args()

    base = (a.base or load_env_value("IMAGE_API_BASE")).strip().rstrip("/")
    key = load_env_value("IMAGE_API_KEY")

    if a.check_models:
        models_url = f"{base or '<IMAGE_API_BASE>'}/v1/models"
        if a.dry_run:
            print("DryRun models check:")
            print(json.dumps({"endpoint": models_url, "api_key_set": bool(key)}, ensure_ascii=False, indent=2))
            return
        if not base:
            sys.exit("IMAGE_API_BASE env var (or --base) is not set. Copy .env.example or export IMAGE_API_BASE.")
        if not key:
            sys.exit("IMAGE_API_KEY env var is not set. Copy .env.example or export IMAGE_API_KEY.")
        resp = requests.get(models_url, headers={"Authorization": f"Bearer {key}"}, timeout=60)
        print(f"GET /v1/models -> HTTP {resp.status_code}")
        if resp.status_code != 200:
            print(resp.text[:2500])
            sys.exit(1)
        data = resp.json().get("data") or []
        ids = sorted(str(m.get("id", "")) for m in data if isinstance(m, dict))
        print(f"Available models ({len(ids)}):", ", ".join(ids) if ids else "(none)")
        return

    if not a.out:
        sys.exit("Provide --out <path> (or use --check-models)")

    if a.prompt_file:
        with open(a.prompt_file, encoding="utf-8") as fh:
            prompt = fh.read().strip()
    elif a.prompt:
        prompt = a.prompt.strip()
    else:
        sys.exit("Provide --prompt or --prompt-file")

    if not a.dry_run:
        if not base:
            sys.exit("IMAGE_API_BASE env var (or --base) is not set. Copy .env.example or export IMAGE_API_BASE.")
        if not key:
            sys.exit("IMAGE_API_KEY env var is not set. Copy .env.example or export IMAGE_API_KEY.")

    endpoint = f"{base or '<IMAGE_API_BASE>'}/v1/images/{'edits' if a.ref else 'generations'}"
    if a.dry_run:
        summary = {
            "endpoint": endpoint,
            "model": a.model,
            "size": a.size,
            "quality": a.quality,
            "background": a.background,
            "refs": a.ref,
            "out": a.out,
            "prompt_chars": len(prompt),
            "api_key_set": bool(key),
        }
        print("DryRun request summary:")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    headers = {"Authorization": f"Bearer {key}"}
    t0 = time.time()

    if a.ref:
        files = []
        opened = []
        try:
            for r in a.ref:
                fh = open(r, "rb")
                opened.append(fh)
                ext = os.path.splitext(r)[1].lower()
                mime = "image/png" if ext == ".png" else "image/jpeg"
                files.append(("image[]", (os.path.basename(r), fh, mime)))
            data_form = {
                "model": a.model,
                "prompt": prompt,
                "size": a.size,
                "quality": a.quality,
                "output_format": "png",
                "background": a.background,
            }
            resp = requests.post(
                endpoint,
                headers=headers,
                data=data_form,
                files=files,
                timeout=300,
            )
        finally:
            for fh in opened:
                fh.close()
    else:
        payload = {
            "model": a.model,
            "prompt": prompt,
            "n": 1,
            "size": a.size,
            "quality": a.quality,
            "output_format": "png",
            "background": a.background,
        }
        resp = requests.post(
            endpoint,
            headers={**headers, "Content-Type": "application/json"},
            json=payload,
            timeout=300,
        )

    dt = time.time() - t0
    print(f"HTTP {resp.status_code} in {dt:.1f}s")
    if resp.status_code != 200:
        print(resp.text[:2500])
        sys.exit(1)

    res = resp.json()
    item = (res.get("data") or [{}])[0]
    if item.get("b64_json"):
        raw = base64.b64decode(item["b64_json"])
    elif item.get("url"):
        raw = requests.get(item["url"], timeout=120).content
    else:
        print("Unexpected response:", json.dumps(res, ensure_ascii=False)[:2000])
        sys.exit(1)

    im = Image.open(io.BytesIO(raw))
    im.save(a.out)
    print(f"Saved {a.out} ({im.size}, {im.mode})")
    if "usage" in res:
        print("usage:", json.dumps(res["usage"], ensure_ascii=False))


if __name__ == "__main__":
    main()
