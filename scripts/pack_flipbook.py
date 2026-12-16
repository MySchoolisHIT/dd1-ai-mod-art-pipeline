"""Pack matted PNG frames into a Darkest Dungeon flipbook spritesheet, .atlas, and Spine 2.1.27 .skel.

Generic, hero-agnostic packer supporting optional reference hero comparison and floor shadows.
"""
import argparse
import glob
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(__file__))
import spine21
from dd1_grade import EMISSIVE_HUES, PRESETS, apply_dd1_grade, make_locked_grain
from video_to_frames import from_pma, to_pma


def parse_atlas_regions(path):
    """Return dict region_name -> (x, y, w, h) from a libgdx .atlas file."""
    lines = [ln.rstrip("\r\n") for ln in open(path, encoding="utf-8")]
    regs = {}
    cur = None
    for ln in lines:
        if ln and not ln.startswith(" ") and not ln.endswith(".png") and ":" not in ln:
            cur = ln.strip()
            regs[cur] = {}
        elif cur and ":" in ln:
            k, v = ln.strip().split(":", 1)
            regs[cur][k.strip()] = v.strip()
    out = {}
    for name, d in regs.items():
        if "xy" in d and "size" in d:
            x, y = [int(z.strip()) for z in d["xy"].split(",")]
            w, h = [int(z.strip()) for z in d["size"].split(",")]
            out[name] = (x, y, w, h)
    return out


def make_default_floor(w=357, h=63):
    """Generate a clean soft elliptical ground shadow in straight alpha."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(im)
    pad_x = max(12, w // 10)
    pad_y = max(6, h // 6)
    draw.ellipse((pad_x, pad_y, w - pad_x, h - pad_y), fill=(12, 10, 14, 155))
    return im.filter(ImageFilter.GaussianBlur(radius=6))


def load_floor_shadow(floor_png=None, ref_atlas=None, ref_png=None):
    """Load straight-alpha ground shadow from PNG, reference PMA atlas, or generate fallback."""
    if floor_png:
        return Image.open(floor_png).convert("RGBA")
    if ref_atlas and ref_png and os.path.exists(ref_atlas) and os.path.exists(ref_png):
        regs = parse_atlas_regions(ref_atlas)
        if "floor" in regs:
            fx, fy, fw, fh = regs["floor"]
            ref_sheet = Image.open(ref_png).convert("RGBA")
            return from_pma(ref_sheet.crop((fx, fy, fx + fw, fy + fh)))
    return make_default_floor()


def extract_ref_region(ref_atlas, ref_png, region_name):
    """Extract a named region from a PMA reference sheet as straight-alpha RGBA."""
    if not (ref_atlas and ref_png and os.path.exists(ref_atlas) and os.path.exists(ref_png)):
        return None
    regs = parse_atlas_regions(ref_atlas)
    if region_name not in regs:
        return None
    rx, ry, rw, rh = regs[region_name]
    ref_sheet = Image.open(ref_png).convert("RGBA")
    return from_pma(ref_sheet.crop((rx, ry, rx + rw, ry + rh)))


def feet_band_cx(im, box):
    """Mean X of opaque pixels inside the bottom 12% of the opaque bounding box."""
    x0, y0, x1, y1 = box
    h = max(1, y1 - y0)
    band_y0 = max(y0, y1 - max(4, int(round(h * 0.12))))
    alpha = np.asarray(im.getchannel("A"))[band_y0:y1, x0:x1]
    ys, xs = np.where(alpha > 128)
    if len(xs) == 0:
        return (x0 + x1) / 2.0
    return float(x0 + xs.mean())


def normalize_frames(paths, target_h=430, pad=2, no_x_clamp=False):
    raw_imgs = [Image.open(p).convert("RGBA") for p in paths]
    boxes = []
    feet_xs = []
    for im in raw_imgs:
        b = im.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox()
        if not b:
            raise ValueError("Empty frame encountered")
        boxes.append(b)
        feet_xs.append(feet_band_cx(im, b))

    ref_feet_y = int(round(float(np.median([b[3] for b in boxes]))))
    f0_feet_cx = feet_xs[0]
    med_feet_cx = float(np.median(feet_xs))

    anchored_boxes = []
    shifts = []
    for im, b, fcx in zip(raw_imgs, boxes, feet_xs):
        dy = ref_feet_y - b[3]
        dx = 0
        if not no_x_clamp:
            drift = fcx - med_feet_cx
            if abs(drift) > 6.0:
                dx = int(round(-(drift - math.copysign(6.0, drift))))
        shifts.append((dx, dy))
        anchored_boxes.append((b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy))

    ux0 = min(b[0] for b in anchored_boxes)
    uy0 = min(b[1] for b in anchored_boxes)
    ux1 = max(b[2] for b in anchored_boxes)
    uy1 = max(b[3] for b in anchored_boxes)
    union_w = max(1, ux1 - ux0)
    union_h = max(1, uy1 - uy0)

    scale = float(target_h) / float(union_h)
    cell_w = int(math.ceil(union_w * scale)) + pad * 2
    cell_h = int(round(target_h)) + pad * 2

    norm_frames = []
    scaled_w = max(1, int(round(union_w * scale)))
    scaled_h = int(round(target_h))
    for im, (dx, dy) in zip(raw_imgs, shifts):
        tmp = Image.new("RGBA", (union_w, union_h), (0, 0, 0, 0))
        tmp.alpha_composite(im, (dx - ux0, dy - uy0))
        resized = from_pma(to_pma(tmp).resize((scaled_w, scaled_h), Image.BILINEAR))
        cell = Image.new("RGBA", (cell_w, cell_h), (0, 0, 0, 0))
        cell.alpha_composite(resized, (pad, pad))
        norm_frames.append(cell)

    feet_cx_in_cell = pad + (f0_feet_cx - ux0) * scale
    return norm_frames, cell_w, cell_h, feet_cx_in_cell


def compute_sheet_layout(n, cell_w, cell_h, fw, fh, gap=4, margin=3, max_w=3072):
    """Compute spritesheet grid dimensions and floor placement for n uniform cells."""
    cols = min(n, max(1, (max_w - margin * 2 + gap) // (cell_w + gap)))
    rows = math.ceil(n / cols)
    last_row_count = n % cols if (n % cols) != 0 else cols
    rem_x = margin + last_row_count * (cell_w + gap)
    sheet_w = margin * 2 + cols * cell_w + (cols - 1) * gap
    if last_row_count < cols and rem_x + fw + margin <= sheet_w:
        floor_xy = (rem_x, margin + (rows - 1) * (cell_h + gap))
        sheet_h = margin * 2 + rows * cell_h + (rows - 1) * gap
    else:
        floor_xy = (margin, margin + rows * (cell_h + gap))
        sheet_w = max(sheet_w, margin * 2 + fw)
        sheet_h = margin * 2 + rows * cell_h + rows * gap + fh
    return cols, rows, floor_xy, sheet_w, sheet_h


def pack_sheet_and_atlas(frames, anim_name, floor_img, cell_w, cell_h, png_path, atlas_path):
    n = len(frames)
    gap = 4
    margin = 3
    fw, fh = floor_img.size
    cols, rows, floor_xy, sheet_w, sheet_h = compute_sheet_layout(
        n, cell_w, cell_h, fw, fh, gap=gap, margin=margin, max_w=3072
    )

    if sheet_w > 3072 or sheet_h > 2048:
        raise ValueError(f"Spritesheet {sheet_w}x{sheet_h} exceeds DD1 safe limit (3072x2048)")

    sheet = Image.new("RGBA", (sheet_w, sheet_h), (0, 0, 0, 0))
    lines = [
        "",
        os.path.basename(png_path),
        f"size: {sheet_w},{sheet_h}",
        "format: RGBA8888",
        "filter: Linear,Linear",
        "repeat: none",
    ]
    for k, fr in enumerate(frames):
        r = k // cols
        c = k % cols
        px = margin + c * (cell_w + gap)
        py = margin + r * (cell_h + gap)
        sheet.alpha_composite(fr, (px, py))
        lines.extend([
            f"{anim_name}_{k:03d}",
            "  rotate: false",
            f"  xy: {px}, {py}",
            f"  size: {cell_w}, {cell_h}",
            f"  orig: {cell_w}, {cell_h}",
            "  offset: 0, 0",
            "  index: -1",
        ])

    sheet.alpha_composite(floor_img, floor_xy)
    lines.extend([
        "floor",
        "  rotate: false",
        f"  xy: {floor_xy[0]}, {floor_xy[1]}",
        f"  size: {fw}, {fh}",
        f"  orig: {fw}, {fh}",
        "  offset: 0, 0",
        "  index: -1",
    ])

    os.makedirs(os.path.dirname(png_path), exist_ok=True)
    os.makedirs(os.path.dirname(atlas_path), exist_ok=True)
    to_pma(sheet).save(png_path)
    with open(atlas_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    return sheet_w, sheet_h


def build_skel(hero, anim_name, n_frames, cell_w, cell_h, feet_cx_in_cell, duration, sp_scale, ref_skel, skel_path, y_offset=0.0):
    raw_tpl = open(ref_skel, "rb").read()
    d = spine21.parse(raw_tpl)

    w_sp = float(cell_w * sp_scale)
    h_sp = float(cell_h * sp_scale)
    x_sp = float((cell_w / 2.0 - feet_cx_in_cell) * sp_scale)
    y_sp = float((h_sp / 2.0) + float(y_offset))

    d["hash"] = f"{hero}-rework-{anim_name}"
    d["width"] = w_sp
    d["height"] = h_sp

    slots = [{"name": "floor", "bone": 0, "color": -1, "attachment": "floor", "additive": False}]
    default_skin = [(0, [("floor", {
        "name": None, "type": 0, "path": None,
        "x": 0.0, "y": 0.0, "sx": 1.0, "sy": 1.0, "rot": 0.0,
        "w": 178.5, "h": 31.5, "color": -1,
    })])]

    dt = float(duration) / float(n_frames)
    slot_timelines = []
    for k in range(n_frames):
        reg = f"{anim_name}_{k:03d}"
        si = k + 1
        slots.append({
            "name": reg, "bone": 0, "color": -1,
            "attachment": reg if k == 0 else None,
            "additive": False,
        })
        default_skin.append((si, [(reg, {
            "name": None, "type": 0, "path": None,
            "x": x_sp, "y": y_sp, "sx": 1.0, "sy": 1.0, "rot": 0.0,
            "w": w_sp, "h": h_sp, "color": -1,
        })]))
        t0 = k * dt
        t1 = (k + 1) * dt
        if k == 0:
            tl = [(0.0, reg), (t1, None), (float(duration), reg)]
        else:
            tl = [(0.0, None), (t0, reg), (t1, None)]
        slot_timelines.append((si, [(spine21.T_ATTACHMENT, tl)]))

    d["slots"] = slots
    d["default_skin"] = default_skin
    d["skins"] = []
    d["animations"] = [{
        "name": anim_name,
        "slots": slot_timelines,
        "bones": [],
        "events": [],
    }]

    out_bytes = spine21.dump(d)
    os.makedirs(os.path.dirname(skel_path), exist_ok=True)
    with open(skel_path, "wb") as fh:
        fh.write(out_bytes)

    parsed = spine21.parse(open(skel_path, "rb").read())
    assert parsed["animations"][0]["name"] == anim_name
    assert len(parsed["slots"]) == n_frames + 1
    return len(out_bytes), x_sp, y_sp, w_sp, h_sp


def render_preview_gif(hero, norm_frames, cell_w, cell_h, feet_cx_in_cell, floor_img, duration, out_gif, ref_img=None, ref_region="idle_000"):
    fw, fh = floor_img.size
    ph = max(540, cell_h + 110)
    baseline_y = ph - 55

    if ref_img is not None:
        pw = max(620, cell_w + ref_img.width + 220)
        ref_cx = max(140, ref_img.width // 2 + 50)
        hero_cx = pw - max(cell_w // 2 + 40, 185)
    else:
        pw = max(460, cell_w + 160)
        hero_cx = pw // 2

    gif_frames = []
    frame_ms = max(20, int(round(1000.0 * duration / len(norm_frames))))
    for fr in norm_frames:
        bg = Image.new("RGBA", (pw, ph), (24, 22, 26, 255))
        draw = ImageDraw.Draw(bg)
        draw.line([(20, baseline_y), (pw - 20, baseline_y)], fill=(58, 52, 64, 255), width=1)
        if ref_img is not None:
            bg.alpha_composite(floor_img, (ref_cx - fw // 2, baseline_y - fh // 2))
            bg.alpha_composite(ref_img, (ref_cx - ref_img.width // 2, baseline_y - ref_img.height + 6))
            draw.text((24, 16), f"Reference ({ref_region})", fill=(200, 195, 185, 255))

        bg.alpha_composite(floor_img, (hero_cx - fw // 2, baseline_y - fh // 2))
        fx = int(round(hero_cx - feet_cx_in_cell))
        fy = baseline_y - cell_h + 6
        bg.alpha_composite(fr, (fx, fy))
        label_x = hero_cx - 80 if ref_img is not None else 24
        draw.text((label_x, 16), f"{hero} ({len(norm_frames)}f @ {1000.0/frame_ms:.1f}fps)", fill=(230, 215, 190, 255))
        gif_frames.append(bg.convert("RGB").convert("P", palette=Image.ADAPTIVE, colors=255))

    os.makedirs(os.path.dirname(os.path.abspath(out_gif)), exist_ok=True)
    gif_frames[0].save(
        out_gif, save_all=True, append_images=gif_frames[1:],
        duration=frame_ms, loop=0, disposal=2,
    )


def main():
    ap = argparse.ArgumentParser(description="Pack matted PNG frames into a DD1 PMA flipbook spritesheet, .atlas, and Spine 2.1.27 .skel.")
    ap.add_argument("--frames-dir", required=True, help="Directory of ordered matted RGBA frames (*.png)")
    ap.add_argument("--anim", required=True, help="Animation name (e.g., idle, combat, walk)")
    ap.add_argument("--hero", required=True, help="Hero identifier (e.g., my_hero)")
    ap.add_argument("--skin", default="A", help="Hero palette suffix (default: A -> <hero>_A)")
    ap.add_argument("--out-mod", required=True, help="Path to mod root directory")
    ap.add_argument("--ref-skel", required=True, help="Template Spine 2.1.27 .skel (e.g., an existing DD1 flipbook .skel)")
    ap.add_argument("--floor-png", default=None, help="Optional standalone straight-alpha floor shadow PNG")
    ap.add_argument("--ref-atlas", default=None, help="Optional reference .atlas to crop floor / comparison frame")
    ap.add_argument("--ref-png", default=None, help="Optional reference PMA .png paired with --ref-atlas")
    ap.add_argument("--ref-region", default="idle_000", help="Region name in --ref-atlas for side-by-side preview GIF")
    ap.add_argument("--duration", type=float, default=2.0, help="Animation loop duration in seconds")
    ap.add_argument("--target-h", type=int, default=430, help="Desired world-equivalent sprite height in pixels (default: 430)")
    ap.add_argument("--sp-scale", type=float, default=0.645, help="Pixel-to-Spine attachment scale factor at target-h (default: 0.645)")
    ap.add_argument("--y-offset", type=float, default=0.0, help="Vertical Spine-unit offset relative to flush floor y_bot=0 (default: 0.0; pass -4.0 for legacy slight shadow sink)")
    ap.add_argument("--no-auto-fit", action="store_true", help="Fail immediately if --target-h exceeds 3072x2048 instead of stepping down packed pixel height")
    ap.add_argument("--no-x-clamp", action="store_true", help="Disable +/-6px horizontal feet drift clamping")
    ap.add_argument("--dd1-grade", choices=list(PRESETS.keys()), default="none", help="Optional straight-alpha DD1 value/shadow/grain grading preset before PMA packing")
    ap.add_argument("--no-emissive-protect", action="store_true", help="Disable emissive VFX protection during --dd1-grade")
    ap.add_argument("--emissive-hue", choices=list(EMISSIVE_HUES), default="none", help="Emissive VFX hue preset to protect during --dd1-grade (default: none)")
    ap.add_argument("--preview-gif", default=None, help="Optional output path for dark-background preview GIF")
    a = ap.parse_args()

    paths = sorted(glob.glob(os.path.join(a.frames_dir, "*.png")))
    if not paths:
        raise SystemExit(f"No PNGs found in {a.frames_dir}")

    floor_img = load_floor_shadow(a.floor_png, a.ref_atlas, a.ref_png)
    fw, fh = floor_img.size

    candidates = [a.target_h] if a.no_auto_fit else [a.target_h] + [
        h for h in (540, 500, 470, 440, 405, 380, 360, 340, 320, 280) if h < a.target_h
    ]
    chosen = None
    last_attempt = None
    for try_h in candidates:
        norm_frames, cw, ch, feet_cx = normalize_frames(paths, target_h=try_h, no_x_clamp=a.no_x_clamp)
        _, _, _, try_sw, try_sh = compute_sheet_layout(len(norm_frames), cw, ch, fw, fh)
        last_attempt = (try_h, norm_frames, cw, ch, feet_cx, try_sw, try_sh)
        if try_sw <= 3072 and try_sh <= 2048:
            chosen = last_attempt
            break

    if chosen is None:
        packed_h, norm_frames, cw, ch, feet_cx, try_sw, try_sh = last_attempt
        if not a.no_auto_fit:
            raise ValueError(f"Spritesheet {try_sw}x{try_sh} exceeds DD1 safe limit (3072x2048) even at packed_h={packed_h}")
    else:
        packed_h, norm_frames, cw, ch, feet_cx, try_sw, try_sh = chosen

    sp_eff = a.sp_scale * (float(a.target_h) / float(packed_h))
    if packed_h != a.target_h:
        print(f"Auto-fit packed_h={packed_h} (world_h={a.target_h}, sp_eff={sp_eff:.6f}) -> sheet {try_sw}x{try_sh}")

    if a.dd1_grade != "none":
        shared_grain = make_locked_grain(ch, cw, seed=42)
        anim_grain = PRESETS[a.dd1_grade]["anim_grain"]
        norm_frames = [
            apply_dd1_grade(
                fr,
                preset=a.dd1_grade,
                grain_strength=anim_grain,
                locked_grain=shared_grain,
                protect_emissive=not a.no_emissive_protect,
                emissive_hue=a.emissive_hue,
            )
            for fr in norm_frames
        ]

    hero_dir = os.path.join(a.out_mod, "heroes", a.hero)
    png_path = os.path.join(hero_dir, f"{a.hero}_{a.skin}", "anim", f"{a.hero}.sprite.{a.anim}.png")
    atlas_path = os.path.join(hero_dir, "anim", f"{a.hero}.sprite.{a.anim}.atlas")
    skel_path = os.path.join(hero_dir, "anim", f"{a.hero}.sprite.{a.anim}.skel")

    sw, sh = pack_sheet_and_atlas(norm_frames, a.anim, floor_img, cw, ch, png_path, atlas_path)
    sz, x_sp, y_sp, w_sp, h_sp = build_skel(
        a.hero, a.anim, len(norm_frames), cw, ch, feet_cx, a.duration, sp_eff, a.ref_skel, skel_path, y_offset=a.y_offset
    )
    print(f"Packed {a.hero}.{a.anim}: {len(norm_frames)} frames, cell={cw}x{ch}, packed_h={packed_h}, world_h={a.target_h}, sp_eff={sp_eff:.6f}, sheet={sw}x{sh}, skel={sz}B, spine_pos=({x_sp:.1f},{y_sp:.1f}) size=({w_sp:.1f},{h_sp:.1f})")

    if a.preview_gif:
        ref_img = extract_ref_region(a.ref_atlas, a.ref_png, a.ref_region)
        render_preview_gif(a.hero, norm_frames, cw, ch, feet_cx, floor_img, a.duration, a.preview_gif, ref_img=ref_img, ref_region=a.ref_region)
        print(f"Saved preview GIF: {a.preview_gif}")


if __name__ == "__main__":
    main()
