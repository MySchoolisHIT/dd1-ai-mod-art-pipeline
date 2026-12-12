"""Video -> frames -> chroma-key matte -> preview GIF + contact sheet + loop-seam report.

Usage:
  python scripts/video_to_frames.py --video path/to/idle_video.mp4 --frames 30
Outputs next to the video: frames_raw/, frames_cut/, preview_dark.gif, contact.png, report.txt
"""
import argparse, os, subprocess, glob, shutil
from collections import deque
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"


def probe_count(video):
    out = subprocess.run([FFMPEG, "-i", video, "-map", "0:v:0", "-c", "copy", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    import re
    m = re.findall(r"frame=\s*(\d+)", out)
    return int(m[-1]) if m else 0


def extract_all(video, d):
    os.makedirs(d, exist_ok=True)
    for f in glob.glob(os.path.join(d, "*.png")):
        os.remove(f)
    subprocess.run([FFMPEG, "-loglevel", "error", "-i", video, os.path.join(d, "f_%04d.png")], check=True)
    return sorted(glob.glob(os.path.join(d, "f_*.png")))


def to_pma(im):
    """Convert straight-alpha RGBA image to premultiplied alpha (PMA) required by Darkest Dungeon."""
    a = np.asarray(im.convert("RGBA")).astype(np.float32)
    al = a[..., 3:4] / 255.0
    rgb = np.floor(a[..., :3] * al + 0.5).clip(0, 255)
    # Guarantee max(R,G,B) <= Alpha strictly everywhere and zero RGB where alpha==0
    al_u8 = a[..., 3].astype(np.uint8)
    rgb = np.minimum(rgb, a[..., 3:4]).astype(np.uint8)
    rgb[al_u8 == 0] = 0
    return Image.fromarray(np.dstack([rgb, al_u8]), "RGBA")


def from_pma(im):
    """Un-premultiply a PMA RGBA image back to straight alpha before compositing."""
    a = np.asarray(im.convert("RGBA")).astype(np.float32)
    al = a[..., 3]
    denom = np.maximum(al, 1.0)[..., None]
    rgb = np.clip(a[..., :3] * 255.0 / denom, 0.0, 255.0).astype(np.uint8)
    rgb[al == 0] = 0
    return Image.fromarray(np.dstack([rgb, al.astype(np.uint8)]), "RGBA")


def key_blue_smart(img, bg):
    rgb = np.asarray(img.convert("RGB")).astype(np.float32)
    h, w, _ = rgb.shape
    dist = np.linalg.norm(rgb - bg, axis=-1)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    dom = b - np.maximum(r, g)
    bg_dom = bg[2] - max(bg[0], bg[1])
    t = dom / max(bg_dom, 1.0)
    cand = (t >= 0.25) & (dist < 145.0)
    alpha = np.clip((0.58 - t) / (0.58 - 0.22), 0.0, 1.0)

    visited = np.zeros((h, w), dtype=bool)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if cand[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if cand[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    while q:
        cy, cx = q.popleft()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and cand[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    # Interior royal-blue holes (e.g. small cape tears compressed by H.264) have high (b-g) and low (g-r),
    # whereas the sapphire hilt gem is sky/cyan-blue with high (g-r) >= 30 and lower (b-g).
    royal_blue_hole = ((b - g) > 95.0) & ((g - r) < 30.0) & (dist < 110.0)
    bg_mask = visited | (dist < 42.0) | royal_blue_hole
    m_img = Image.fromarray((bg_mask.astype(np.uint8) * 255))
    dilated = np.asarray(m_img.filter(ImageFilter.MaxFilter(5))) > 0

    final_alpha = np.where(dilated, alpha, 1.0)
    final_alpha = np.where(final_alpha <= 0.01, 0.0, final_alpha)

    # True background color unmixing + blue despill inside dilated fringe
    a3 = final_alpha[..., None]
    fg = np.clip((rgb - (1.0 - a3) * bg) / np.maximum(a3, 0.12), 0.0, 255.0)
    max_rg = np.maximum(fg[..., 0], fg[..., 1])
    fg_b = np.minimum(fg[..., 2], max_rg)
    fg = np.dstack([fg[..., 0], fg[..., 1], fg_b])

    # Gently attenuate residual fringe brightness on low-alpha outer pixels around ink outlines
    fringe_att = np.where(final_alpha < 0.75, final_alpha / 0.75, 1.0)[..., None]
    fg = fg * fringe_att

    out_rgb = np.where(dilated[..., None], fg, rgb)
    out_rgb[final_alpha <= 0.01] = 0.0
    out = np.dstack([out_rgb, final_alpha * 255.0]).clip(0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def key_green_smart(img, bg=None):
    """Chroma-key solid #00FF00 green screens cleanly while preserving indigo, purple, and cyan-blue details."""
    rgb = np.asarray(img.convert("RGB")).astype(np.float32)
    h, w, _ = rgb.shape
    if bg is None:
        corners = np.concatenate([
            rgb[:20, :20].reshape(-1, 3),
            rgb[:20, -20:].reshape(-1, 3),
            rgb[-20:, :20].reshape(-1, 3),
            rgb[-20:, -20:].reshape(-1, 3),
        ])
        bg = np.median(corners, axis=0)
    dist = np.linalg.norm(rgb - bg, axis=-1)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    dom = g - np.maximum(r, b)
    bg_dom = bg[1] - max(bg[0], bg[2])
    t = dom / max(bg_dom, 1.0)
    cand = (t >= 0.22) & (dist < 165.0)
    alpha = np.clip((0.55 - t) / (0.55 - 0.18), 0.0, 1.0)

    visited = np.zeros((h, w), dtype=bool)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if cand[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if cand[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    while q:
        cy, cx = q.popleft()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and cand[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    green_hole = ((g - np.maximum(r, b)) > 65.0) & (dist < 135.0)
    bg_mask = visited | (dist < 42.0) | green_hole
    m_img = Image.fromarray((bg_mask.astype(np.uint8) * 255))
    dilated = np.asarray(m_img.filter(ImageFilter.MaxFilter(5))) > 0

    final_alpha = np.where(dilated, alpha, 1.0)
    final_alpha = np.where(final_alpha <= 0.01, 0.0, final_alpha)

    a3 = final_alpha[..., None]
    fg = np.clip((rgb - (1.0 - a3) * bg) / np.maximum(a3, 0.12), 0.0, 255.0)
    max_rb = np.maximum(fg[..., 0], fg[..., 2])
    fg_g = np.minimum(fg[..., 1], max_rb)
    fg = np.dstack([fg[..., 0], fg_g, fg[..., 2]])

    fringe_att = np.where(final_alpha < 0.75, final_alpha / 0.75, 1.0)[..., None]
    fg = fg * fringe_att

    out_rgb = np.where(dilated[..., None], fg, rgb)
    out_rgb[final_alpha <= 0.01] = 0.0
    out = np.dstack([out_rgb, final_alpha * 255.0]).clip(0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--frames", type=int, default=30)
    ap.add_argument("--prefix", default="idle")
    ap.add_argument("--fps", type=float, default=15.0)
    ap.add_argument("--start-frame", type=int, default=0)
    ap.add_argument("--end-frame", type=int, default=-1)
    ap.add_argument("--key-color", choices=["green", "blue"], default="green")
    a = ap.parse_args()
    base = os.path.dirname(a.video)
    raw = extract_all(a.video, os.path.join(base, "frames_all"))
    n = len(raw)
    first = Image.open(raw[0]).convert("RGB")
    W, H = first.size
    arr = np.asarray(first).astype(np.float32)
    corners = np.concatenate([arr[:20, :20].reshape(-1, 3), arr[:20, -20:].reshape(-1, 3),
                              arr[-20:, :20].reshape(-1, 3), arr[-20:, -20:].reshape(-1, 3)])
    bg = np.median(corners, axis=0)
    # loop: drop final frame if it duplicates the first (first/last frame identical) when using full range
    last_diff = np.abs(np.asarray(Image.open(raw[-1]).convert("RGB")).astype(np.float32) - arr).mean()
    if a.start_frame > 0 or a.end_frame >= 0:
        sf = max(0, a.start_frame)
        ef = n if a.end_frame < 0 else min(n, a.end_frame)
        usable = raw[sf:ef]
    else:
        usable = raw[:-1] if last_diff < 6 else raw
    idx = np.linspace(0, len(usable), a.frames, endpoint=False).astype(int)
    pick = [usable[i] for i in idx]
    cutdir = os.path.join(base, "frames_cut")
    os.makedirs(cutdir, exist_ok=True)
    for f in glob.glob(os.path.join(cutdir, "*.png")):
        os.remove(f)
    key_fn = key_green_smart if a.key_color == "green" else key_blue_smart
    cuts = []
    for k, p in enumerate(pick):
        c = key_fn(Image.open(p), bg)
        c.save(os.path.join(cutdir, f"{a.prefix}_{k:03d}.png"))
        cuts.append(c)
    # consecutive-frame motion stats (on alpha-weighted luminance)
    def lum(im):
        x = np.asarray(im).astype(np.float32)
        return (x[..., :3].mean(-1) * (x[..., 3] / 255.0))
    diffs = [float(np.abs(lum(cuts[i]) - lum(cuts[(i + 1) % len(cuts)])).mean()) for i in range(len(cuts))]
    # bbox drift
    boxes = [c.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox() for c in cuts]
    # preview on dark DD-like bg, scaled to ~430px character height
    hs = [b[3] - b[1] for b in boxes if b]
    scale = 430.0 / max(hs) if hs else 1.0
    pw, ph = int(W * scale), int(H * scale)
    frames_gif = []
    for c in cuts:
        bgim = Image.new("RGBA", (pw, ph), (24, 22, 26, 255))
        bgim.alpha_composite(c.resize((pw, ph), Image.LANCZOS))
        frames_gif.append(bgim.convert("RGB").convert("P", palette=Image.ADAPTIVE, colors=255))
    frame_ms = max(20, int(round(1000.0 / a.fps)))
    frames_gif[0].save(os.path.join(base, "preview_dark.gif"), save_all=True, append_images=frames_gif[1:],
                       duration=frame_ms, loop=0, disposal=2)
    # compare 4 keyframes at full resolution (0, 8, 16, 24)
    k_ids = [i for i in (0, 8, 16, 24) if i < len(cuts)]
    if not k_ids:
        k_ids = list(range(min(4, len(cuts))))
    cmp_img = Image.new("RGBA", (W * len(k_ids), H), (40, 36, 42, 255))
    cmp_draw = ImageDraw.Draw(cmp_img)
    for col_i, fi in enumerate(k_ids):
        cmp_img.alpha_composite(cuts[fi], (col_i * W, 0))
        cmp_draw.text((col_i * W + 12, 10), f"{a.prefix}_{fi:03d}", fill=(220, 210, 190, 255))
    cmp_img.convert("RGB").save(os.path.join(base, "compare.png"))
    # contact sheet
    cols = 10
    rows = (len(cuts) + cols - 1) // cols
    tw, th = pw // 2, ph // 2
    sheet = Image.new("RGBA", (cols * tw, rows * th), (24, 22, 26, 255))
    for k, c in enumerate(cuts):
        t = Image.new("RGBA", (tw, th), (24, 22, 26, 255))
        t.alpha_composite(c.resize((tw, th), Image.LANCZOS))
        ImageDraw.Draw(t).text((4, 4), str(k), fill=(200, 200, 200, 255))
        sheet.alpha_composite(t, ((k % cols) * tw, (k // cols) * th))
    sheet.convert("RGB").save(os.path.join(base, "contact.png"))
    with open(os.path.join(base, "report.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"video {W}x{H}, total frames {n}, bg {bg.round(1).tolist()}, first-last diff {last_diff:.2f}\n")
        fh.write(f"picked {len(cuts)} frames @ {a.fps}fps ({frame_ms}ms/frame), scale to 430px = {scale:.3f}\n")
        fh.write("consecutive diffs: " + " ".join(f"{d:.2f}" for d in diffs) + "\n")
        fh.write(f"loop seam diff (last->first): {diffs[-1]:.2f}, mean {np.mean(diffs):.2f}, max {np.max(diffs):.2f}\n")
        fh.write("bboxes: " + " ".join(str(b) for b in boxes) + "\n")
    print(open(os.path.join(base, "report.txt"), encoding="utf-8").read())


if __name__ == "__main__":
    main()
