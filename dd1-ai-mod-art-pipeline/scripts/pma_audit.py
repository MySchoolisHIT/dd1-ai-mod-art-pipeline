"""Read-only Premultiplied Alpha (PMA) audit for Darkest Dungeon 1 mod RGBA PNGs.

Verifies every RGBA PNG under --mod-root strictly satisfies:
  - max(R, G, B) <= Alpha for all pixels (0.0% overflow)
  - R == G == B == 0 whenever Alpha == 0 (0 zero-alpha color leaks)
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image


def audit_png(path):
    """Return (mode, width, height, total_px, overflow_px, leak_px)."""
    with Image.open(path) as im:
        mode = im.mode
        w, h = im.size
        if mode != "RGBA":
            return mode, w, h, w * h, 0, 0
        arr = np.asarray(im, dtype=np.uint8)
    r, g, b, a = arr[..., 0], arr[..., 1], arr[..., 2], arr[..., 3]
    overflow = int(((r > a) | (g > a) | (b > a)).sum())
    leaks = int(((a == 0) & ((r > 0) | (g > 0) | (b > 0))).sum())
    return mode, w, h, w * h, overflow, leaks


def main():
    ap = argparse.ArgumentParser(description="Audit all PNG assets in a DD1 mod for strict Premultiplied Alpha (PMA).")
    ap.add_argument("--mod-root", default="./mod", help="Path to the mod root folder (default: ./mod)")
    ap.add_argument("--quiet", action="store_true", help="Only print summary and failing files")
    a = ap.parse_args()

    mod_root = os.path.abspath(a.mod_root)
    if not os.path.isdir(mod_root):
        raise SystemExit(f"Mod root directory not found: {mod_root}")

    pngs = []
    for root, _, files in os.walk(mod_root):
        for fn in files:
            if fn.lower().endswith(".png"):
                pngs.append(os.path.join(root, fn))
    pngs.sort()

    rgba_count = 0
    other_count = 0
    failures = []

    for path in pngs:
        rel = os.path.relpath(path, mod_root).replace("\\", "/")
        mode, w, h, total_px, overflow, leaks = audit_png(path)
        if mode != "RGBA":
            other_count += 1
            if not a.quiet:
                print(f"[SKIP] {rel} ({mode} {w}x{h})")
            continue
        rgba_count += 1
        pct = (100.0 * overflow / total_px) if total_px else 0.0
        if overflow > 0 or leaks > 0:
            failures.append((rel, w, h, overflow, pct, leaks))
            print(f"[FAIL] {rel} ({w}x{h}): overflow={overflow} ({pct:.3f}%), zero_alpha_leaks={leaks}")
        elif not a.quiet:
            print(f"[PASS] {rel} ({w}x{h}): overflow=0 (0.0%), zero_alpha_leaks=0")

    print(f"\nPMA Audit Summary ({mod_root}): total_pngs={len(pngs)}, rgba={rgba_count}, non_rgba={other_count}, failures={len(failures)}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
