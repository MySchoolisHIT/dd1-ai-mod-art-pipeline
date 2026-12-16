"""Generate a multi-preset DD1 Route B grading visual comparison board over a real backdrop.

Accepts straight-alpha sprite PNGs (or PMA PNGs with --pma), prints bimodal luminance stats
(`mean`, `p50`, `p90`, `dark<25%`, `dark<64%`) + recommend_dd1_preset() per input, and renders
a comparison grid onto --out without modifying any mod files.
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
from dd1_grade import (
    EMISSIVE_HUES,
    PRESETS,
    apply_dd1_grade,
    make_locked_grain,
    measure_luminance_stats,
    recommend_dd1_preset,
)
from video_to_frames import from_pma, to_pma

DEFAULT_PRESETS = ["none", "dark_preserve", "subtle", "subtle_dark", "medium_dark", "balanced", "post_heavy_v2"]


def load_font(size):
    for p in (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\arial.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def parse_input_spec(spec):
    if "=" in spec and not os.path.exists(spec):
        label, path = spec.split("=", 1)
        return label.strip(), path.strip()
    path = spec.strip()
    return os.path.splitext(os.path.basename(path))[0], path


def trim_alpha(im, thresh=14, pad=2):
    box = im.getchannel("A").point(lambda v: 255 if v > thresh else 0).getbbox()
    if not box:
        return im
    return im.crop((
        max(0, box[0] - pad),
        max(0, box[1] - pad),
        min(im.width, box[2] + pad),
        min(im.height, box[3] + pad),
    ))


def scale_to_h(im, target_h):
    sc = float(target_h) / max(1, im.height)
    nw = max(1, int(round(im.width * sc)))
    return from_pma(to_pma(im).resize((nw, target_h), Image.BILINEAR))


def make_backdrop_tile(backdrop_path, cell_w, cell_h):
    if not backdrop_path:
        return Image.new("RGBA", (cell_w, cell_h), (24, 22, 26, 255))
    with Image.open(backdrop_path) as raw_bg:
        bg = raw_bg.convert("RGBA")
    # Crop lower-center architectural/floor region matching cell aspect ratio
    bw, bh = bg.size
    target_ar = cell_w / float(cell_h)
    crop_h = bh
    crop_w = int(round(crop_h * target_ar))
    if crop_w > bw:
        crop_w = bw
        crop_h = int(round(crop_w / target_ar))
    x0 = max(0, (bw - crop_w) // 2)
    y0 = max(0, bh - crop_h)
    return bg.crop((x0, y0, x0 + crop_w, y0 + crop_h)).resize((cell_w, cell_h), Image.LANCZOS)


def draw_sprite_on_cell(tile_bg, sprite, floor_y):
    cell = tile_bg.copy()
    ew = max(110, int(round(sprite.width * 0.55)))
    sh = Image.new("RGBA", (ew, 22), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([0, 0, ew - 1, 21], fill=(5, 4, 8, 165))
    cx = cell.width // 2
    cell.alpha_composite(sh, (cx - ew // 2, floor_y - 11))
    cell.alpha_composite(sprite, (cx - sprite.width // 2, floor_y - sprite.height))
    return cell


def main():
    ap = argparse.ArgumentParser(description="Render multi-preset DD1 grading comparison board over a backdrop.")
    ap.add_argument("--inputs", nargs="+", required=True, help="One or more <path> or <label>=<path> sprite PNGs")
    ap.add_argument("--pma", action="store_true", help="Un-premultiply inputs via from_pma() before grading")
    ap.add_argument("--backdrop", default=None, help="Optional dungeon backdrop PNG for cell backgrounds")
    ap.add_argument("--presets", nargs="+", default=DEFAULT_PRESETS, help="Presets to compare")
    ap.add_argument("--emissive-hue", choices=list(EMISSIVE_HUES), default="none", help="Emissive VFX hue protection (default: none)")
    ap.add_argument("--anim", action="store_true", help="Use anim_grain + locked grain instead of static_grain")
    ap.add_argument("--display-h", type=int, default=360, help="Display height in pixels per sprite (default: 360)")
    ap.add_argument("--out", required=True, help="Output RGB PNG path")
    a = ap.parse_args()

    for p in a.presets:
        if p not in PRESETS:
            raise SystemExit(f"Unknown preset '{p}'. Valid choices: {', '.join(PRESETS)}")

    loaded = []
    for spec in a.inputs:
        lbl, path = parse_input_spec(spec)
        if not os.path.exists(path):
            raise SystemExit(f"Input image not found: {path}")
        with Image.open(path) as im:
            rgba = im.convert("RGBA")
        if a.pma:
            rgba = from_pma(rgba)
        scaled = scale_to_h(trim_alpha(rgba), a.display_h)
        rec = recommend_dd1_preset(scaled)
        loaded.append((lbl, scaled, rec))

    max_sw = max(im.width for _, im, _ in loaded)
    cell_w = max(340, max_sw + 48)
    cell_h = a.display_h + 56
    tile_bg = make_backdrop_tile(a.backdrop, cell_w, cell_h)

    pad = 20
    gap = 12
    hdr_h = 68
    row_hdr_h = 30
    label_h = 34
    row_total_h = row_hdr_h + cell_h + label_h + 12

    board_w = pad * 2 + len(a.presets) * cell_w + (len(a.presets) - 1) * gap
    board_h = hdr_h + pad + len(loaded) * row_total_h + pad
    board = Image.new("RGBA", (board_w, board_h), (14, 13, 18, 255))
    dr = ImageDraw.Draw(board)

    f_title = load_font(22)
    f_row = load_font(16)
    f_cell = load_font(13)

    dr.text(
        (pad, 14),
        f"DD1 Route B Multi-Preset Grading Comparison (emissive={a.emissive_hue}, grain={'anim' if a.anim else 'static'})",
        fill=(238, 224, 196, 255),
        font=f_title,
    )
    dr.text(
        (pad, 44),
        "Vanilla DD1 target: bimodal ink (<25 ~50-63%, p50 <= 10, mean ~27-37, p90 ~100-120)",
        fill=(176, 186, 198, 255),
        font=f_cell,
    )

    protect = a.emissive_hue != "none"
    print("=== DD1 Grading Comparison Stats ===")
    for r_idx, (lbl, scaled, rec) in enumerate(loaded):
        ry = hdr_h + pad + r_idx * row_total_h
        dr.text((pad, ry), f"{lbl}  [recommend_dd1_preset -> {rec}]", fill=(235, 214, 165, 255), font=f_row)
        print(f"[{lbl}] recommend_dd1_preset={rec}")

        locked_grain = make_locked_grain(scaled.height, scaled.width, seed=42) if a.anim else None
        cy = ry + row_hdr_h
        for c_idx, preset in enumerate(a.presets):
            cfg = PRESETS[preset]
            if cfg is None:
                graded = scaled.copy()
            else:
                g_str = cfg["anim_grain"] if a.anim else cfg["static_grain"]
                graded = apply_dd1_grade(
                    scaled,
                    preset=preset,
                    grain_strength=g_str,
                    locked_grain=locked_grain,
                    protect_emissive=protect,
                    emissive_hue=a.emissive_hue,
                    seed=42,
                )
            st = measure_luminance_stats(graded)
            print(
                f"  {lbl:18s} | {preset:14s} | mean={st['mean']:5.1f} | p50={st['p50']:5.1f} | "
                f"p90={st['p90']:5.1f} | dark<25={st['dark25_pct']:5.1f}% | dark<64={st['dark64_pct']:5.1f}%"
            )

            cx0 = pad + c_idx * (cell_w + gap)
            cell = draw_sprite_on_cell(tile_bg, graded, cell_h - 24)
            board.alpha_composite(cell, (cx0, cy))
            outline = (232, 200, 120, 255) if preset == rec else (72, 66, 82, 255)
            dr.rectangle([cx0, cy, cx0 + cell_w - 1, cy + cell_h - 1], outline=outline, width=2 if preset == rec else 1)
            cap = f"{preset} | m={st['mean']:.1f} p50={st['p50']:.1f} <25={st['dark25_pct']:.0f}% <64={st['dark64_pct']:.0f}%"
            cap_col = (242, 224, 154, 255) if preset == rec else (198, 194, 202, 255)
            dr.text((cx0 + 6, cy + cell_h + 6), cap, fill=cap_col, font=f_cell)

    out_path = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    board.convert("RGB").save(out_path, "PNG")
    print(f"[OK] Saved grading comparison board: {out_path} ({board.size})")


if __name__ == "__main__":
    main()
