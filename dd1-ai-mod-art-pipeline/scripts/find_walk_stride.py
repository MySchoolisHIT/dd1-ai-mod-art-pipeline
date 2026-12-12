"""Find one complete same-foot stride cycle in an extracted walk video frames_all directory.

Crops the bottom 45% (legs/feet) luminance, computes L1 mean diff relative to frame 0,
skips the first local minimum (opposite-foot half-stride swap), and picks the next strong
local minimum marking one full same-foot stride cycle return.
"""
import argparse
import glob
import os
import numpy as np
from PIL import Image


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames-dir", required=True)
    ap.add_argument("--min-frame", type=int, default=14)
    ap.add_argument("--max-frame", type=int, default=65)
    ap.add_argument("--out-report", default=None)
    a = ap.parse_args()

    paths = sorted(glob.glob(os.path.join(a.frames_dir, "f_*.png")))
    if len(paths) < 20:
        raise SystemExit(f"Too few frames in {a.frames_dir}: {len(paths)}")

    im0 = Image.open(paths[0]).convert("L")
    w, h = im0.size
    y0 = int(round(h * 0.55))
    ref = np.asarray(im0)[y0:, :].astype(np.float32)

    diffs = []
    for p in paths:
        arr = np.asarray(Image.open(p).convert("L"))[y0:, :].astype(np.float32)
        diffs.append(float(np.abs(arr - ref).mean()))

    # Identify local minima inside [6 .. min(len-2, max_frame)]
    upper = min(len(diffs) - 2, a.max_frame)
    minima = []
    for t in range(6, upper + 1):
        if diffs[t] <= diffs[t - 1] and diffs[t] <= diffs[t + 1]:
            minima.append((t, diffs[t]))

    # Skip first half-stride swap minimum (typically t < 20 or the very first minimum),
    # choose the best return minimum with t >= a.min_frame after the first minimum.
    candidates = [m for m in minima if m[0] >= a.min_frame]
    if len(minima) >= 2 and minima[0][0] < 24:
        post_first = [m for m in minima[1:] if m[0] >= a.min_frame]
        if post_first:
            candidates = post_first

    if candidates:
        # Prefer the deepest local minimum in [20..50] if available, else overall deepest
        mid_cands = [m for m in candidates if 20 <= m[0] <= 50]
        best_t, best_d = min(mid_cands or candidates, key=lambda x: x[1])
    else:
        sub = [(t, diffs[t]) for t in range(max(20, a.min_frame), min(len(diffs), 50))]
        best_t, best_d = min(sub, key=lambda x: x[1])

    lines = [
        f"total_frames={len(paths)} lower_crop_y={y0}..{h}",
        "local_minima=" + ", ".join(f"{t}:{d:.3f}" for t, d in minima),
        f"chosen_end_frame={best_t} (diff={best_d:.3f})",
        "diffs_0_to_60=" + " ".join(f"{i}:{diffs[i]:.2f}" for i in range(min(61, len(diffs)))),
    ]
    report = "\n".join(lines)
    print(report)
    if a.out_report:
        with open(a.out_report, "w", encoding="utf-8") as fh:
            fh.write(report + "\n")


if __name__ == "__main__":
    main()
