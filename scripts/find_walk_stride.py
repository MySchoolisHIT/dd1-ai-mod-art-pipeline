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


def load_lower_luma(path, y0):
    """Load lower-body luminance array; alpha-weight RGBA cuts to ignore background flicker."""
    with Image.open(path) as im:
        if im.mode == "RGBA":
            arr = np.asarray(im).astype(np.float32)[y0:, :, :]
            lum = 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]
            return lum * (arr[..., 3] / 255.0)
        return np.asarray(im.convert("L"))[y0:, :].astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames-dir", required=True)
    ap.add_argument("--min-frame", type=int, default=None, help="Optional lower bound frame index (auto-scaled from frame count if omitted)")
    ap.add_argument("--max-frame", type=int, default=None, help="Optional upper bound frame index (auto-scaled from frame count if omitted)")
    ap.add_argument("--out-report", default=None)
    a = ap.parse_args()

    paths = sorted(glob.glob(os.path.join(a.frames_dir, "f_*.png")))
    if not paths:
        paths = sorted(glob.glob(os.path.join(a.frames_dir, "*.png")))
    n = len(paths)
    if n < 20:
        raise SystemExit(f"Too few frames in {a.frames_dir}: {n}")

    with Image.open(paths[0]) as im0:
        _, h = im0.size
    y0 = int(round(h * 0.55))
    ref = load_lower_luma(paths[0], y0)

    diffs = [float(np.abs(load_lower_luma(p, y0) - ref).mean()) for p in paths]

    min_f = a.min_frame if a.min_frame is not None else max(8, int(round(n * 0.115)))
    max_f = a.max_frame if a.max_frame is not None else min(n - 2, int(round(n * 0.55)))
    half_cap = int(round(n * 0.28))
    pref_lo = max(min_f, int(round(n * 0.16)))
    pref_hi = min(max_f, int(round(n * 0.52)))

    # Identify genuine local valleys inside [max(4, ~5% of n) .. min(n-2, max_f)]
    # (strictly lower than at least one neighbor and below median diff so flat peak plateaus are ignored)
    start_t = max(4, int(round(n * 0.05)))
    upper = min(len(diffs) - 2, max_f)
    med_diff = float(np.median(diffs[start_t : upper + 1])) if upper >= start_t else float("inf")
    minima = []
    for t in range(start_t, upper + 1):
        if (
            diffs[t] <= diffs[t - 1]
            and diffs[t] <= diffs[t + 1]
            and (diffs[t] < diffs[t - 1] or diffs[t] < diffs[t + 1])
            and diffs[t] <= med_diff
        ):
            minima.append((t, diffs[t]))

    # Skip first half-stride swap minimum (typically t < half_cap or the very first minimum),
    # choose the best return minimum with t >= min_f after the first minimum.
    candidates = [m for m in minima if m[0] >= min_f]
    if len(minima) >= 2 and minima[0][0] < half_cap:
        post_first = [m for m in minima[1:] if m[0] >= min_f]
        if post_first:
            candidates = post_first

    if candidates:
        mid_cands = [m for m in candidates if pref_lo <= m[0] <= pref_hi]
        best_t, best_d = min(mid_cands or candidates, key=lambda x: x[1])
    else:
        sub_lo = max(pref_lo, min_f)
        sub_hi = min(len(diffs), max(sub_lo + 1, pref_hi))
        sub = [(t, diffs[t]) for t in range(sub_lo, sub_hi)]
        best_t, best_d = min(sub, key=lambda x: x[1])

    lines = [
        f"total_frames={n} lower_crop_y={y0}..{h} window={min_f}..{max_f} pref={pref_lo}..{pref_hi}",
        "local_minima=" + ", ".join(f"{t}:{d:.3f}" for t, d in minima),
        f"chosen_end_frame={best_t} (diff={best_d:.3f})",
        "diffs_preview=" + " ".join(f"{i}:{diffs[i]:.2f}" for i in range(min(upper + 1, len(diffs)))),
    ]
    report = "\n".join(lines)
    print(report)
    if a.out_report:
        with open(a.out_report, "w", encoding="utf-8") as fh:
            fh.write(report + "\n")


if __name__ == "__main__":
    main()
