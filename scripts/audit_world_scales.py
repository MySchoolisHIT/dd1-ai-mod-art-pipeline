"""Render a Spine 2.1.27 unified world-scale audit board across all animations for a DD1 hero or monster.

Reads live .skel, .atlas, and PMA .png files, computes each animation's true Spine world dimensions
(`world_h = att.h * att.sy * root.sy`, `world_y_bot = (att.y - att.h * att.sy / 2) * root.sy`),
prints a diagnostic table with floor-grounding warnings, and renders all sprites onto one shared
floor baseline with 75% jaw and 100% reference-crown guides.
"""
import argparse
import glob
import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
import spine21
from pack_flipbook import parse_atlas_regions
from video_to_frames import from_pma

PRIORITY_ANIMS = ("idle", "walk", "combat", "defend")


def load_font(size):
    for p in (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\arial.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def discover_anims(anim_dir, entity_id):
    prefix = f"{entity_id}.sprite."
    found = []
    for p in glob.glob(os.path.join(anim_dir, f"{prefix}*.skel")):
        fn = os.path.basename(p)
        anim = fn[len(prefix):-len(".skel")]
        if anim in ("heroic", "afflicted"):
            continue
        found.append(anim)
    found.sort(key=lambda nm: (PRIORITY_ANIMS.index(nm) if nm in PRIORITY_ANIMS else len(PRIORITY_ANIMS), nm))
    return found


def find_primary_attachment(skel_data, atlas_regs):
    """Pick the first non-floor, non-fx_overlay region attachment from default_skin."""
    for _, atts in skel_data.get("default_skin", []):
        for aname, att in atts:
            if att.get("type", 0) != spine21.A_REGION:
                continue
            reg_name = att.get("path") or aname
            if aname in ("floor", "fx_overlay") or reg_name in ("floor", "fx_overlay"):
                continue
            if reg_name in atlas_regs:
                return reg_name, att
    return None, None


def resolve_png_path(mod_root, entity_type, entity_id, skin, anim):
    if entity_type == "heroes":
        p_skin = os.path.join(mod_root, "heroes", entity_id, f"{entity_id}_{skin}", "anim", f"{entity_id}.sprite.{anim}.png")
        if os.path.exists(p_skin):
            return p_skin
    return os.path.join(mod_root, entity_type, entity_id, "anim", f"{entity_id}.sprite.{anim}.png")


def main():
    ap = argparse.ArgumentParser(description="Audit Spine 2.1.27 world scales across all animations on a shared baseline.")
    ap.add_argument("--mod-root", required=True, help="Path to DD1 mod root directory")
    ap.add_argument("--id", required=True, help="Hero or monster identifier (e.g., my_hero, custom_boss)")
    ap.add_argument("--entity-type", choices=["heroes", "monsters"], default="heroes", help="Entity category (default: heroes)")
    ap.add_argument("--skin", default="A", help="Hero skin suffix (default: A; ignored for monsters)")
    ap.add_argument("--ref-anim", default="idle", help="Reference animation for 100%% crown & 75%% jaw lines (default: idle)")
    ap.add_argument("--anims", nargs="*", default=None, help="Optional explicit animation names (auto-discovered if omitted)")
    ap.add_argument("--out", required=True, help="Output RGB PNG path")
    a = ap.parse_args()

    mod_root = os.path.abspath(a.mod_root)
    anim_dir = os.path.join(mod_root, a.entity_type, a.id, "anim")
    if not os.path.isdir(anim_dir):
        raise SystemExit(f"Animation directory not found: {anim_dir}")

    anims = a.anims if a.anims else discover_anims(anim_dir, a.id)
    if not anims:
        raise SystemExit(f"No animations found for {a.id} in {anim_dir}")

    items = []
    for anim in anims:
        skel_p = os.path.join(anim_dir, f"{a.id}.sprite.{anim}.skel")
        atlas_p = os.path.join(anim_dir, f"{a.id}.sprite.{anim}.atlas")
        png_p = resolve_png_path(mod_root, a.entity_type, a.id, a.skin, anim)
        if not (os.path.exists(skel_p) and os.path.exists(atlas_p) and os.path.exists(png_p)):
            print(f"[SKIP] {anim}: missing .skel/.atlas/.png")
            continue

        with open(skel_p, "rb") as fh:
            skel_data = spine21.parse(fh.read())
        regs = parse_atlas_regions(atlas_p)
        reg_name, att = find_primary_attachment(skel_data, regs)
        if att is None:
            print(f"[SKIP] {anim}: no non-floor region attachment found")
            continue

        root = skel_data["bones"][0]
        rsx, rsy = float(root["sx"]), float(root["sy"])
        world_w = float(att["w"] * att["sx"] * rsx)
        world_h = float(att["h"] * att["sy"] * rsy)
        world_y_bot = float((att["y"] - att["h"] * att["sy"] / 2.0) * rsy)

        rx, ry, rw, rh = regs[reg_name]
        with Image.open(png_p) as sheet_im:
            crop = from_pma(sheet_im.convert("RGBA").crop((rx, ry, rx + rw, ry + rh)))
        items.append((anim, reg_name, crop, world_w, world_h, world_y_bot))

    if not items:
        raise SystemExit(f"No renderable animations found for {a.id}")

    ref_item = next((it for it in items if it[0] == a.ref_anim), None)
    if ref_item is None:
        ref_item = next((it for it in items if it[0] == "combat"), items[0])
    ref_name, _, _, _, ref_world_h, _ = ref_item

    print(f"=== Spine 2.1.27 World-Scale Audit ({a.entity_type}/{a.id}, ref={ref_name} {ref_world_h:.1f}u) ===")
    for anim, reg_name, _, ww, wh, ybot in items:
        ratio = wh / max(ref_world_h, 1e-4)
        warn = f"  [WARN: y_bot={ybot:+.1f}u >15u from floor]" if abs(ybot) > 15.0 else ""
        print(f"  {anim:20s} | reg={reg_name:18s} | world={ww:5.1f}x{wh:5.1f}u | y_bot={ybot:+6.1f}u | ratio={ratio:.2f}x{warn}")

    scale_px = 420.0 / max(ref_world_h, 1.0)
    max_top_u = max(ybot + wh for _, _, _, _, wh, ybot in items)
    min_bot_u = min(ybot for _, _, _, _, _, ybot in items)
    base_y = int(round(max_top_u * scale_px)) + 84
    below_px = max(0, int(round(-min_bot_u * scale_px)))
    canvas_h = max(620, base_y + below_px + 68)

    col_ws = [max(165, int(round(ww * scale_px)) + 28) for _, _, _, ww, _, _ in items]
    pad_x = 36
    canvas_w = max(900, pad_x * 2 + sum(col_ws))

    canvas = Image.new("RGBA", (canvas_w, canvas_h), (22, 20, 26, 255))
    dr = ImageDraw.Draw(canvas)
    f_hdr = load_font(18)
    f_lbl = load_font(14)
    f_sm = load_font(12)

    dr.text((20, 12), f"SPINE WORLD-SCALE AUDIT: {a.entity_type}/{a.id} (ref={ref_name} {ref_world_h:.1f}u)", fill=(238, 224, 198, 255), font=f_hdr)

    for frac, lbl, col in [
        (0.0, "0 floor", (110, 100, 122, 255)),
        (0.75, "75% jaw", (82, 76, 98, 255)),
        (1.0, f"100% {ref_name} ({ref_world_h:.0f}u)", (128, 108, 92, 255)),
    ]:
        ry = int(round(base_y - ref_world_h * scale_px * frac))
        dr.line([(16, ry), (canvas_w - 16, ry)], fill=col, width=1)
        dr.text((20, ry - 15), lbl, fill=(185, 175, 165, 255), font=f_sm)

    cur_x = pad_x
    for (anim, _, im, ww, wh, ybot), cw in zip(items, col_ws):
        pw = max(1, int(round(ww * scale_px)))
        ph = max(1, int(round(wh * scale_px)))
        rs = im.resize((pw, ph), Image.LANCZOS)
        cx = cur_x + cw // 2
        py = int(round(base_y - ybot * scale_px - ph))
        canvas.alpha_composite(rs, (cx - pw // 2, py))

        short_nm = anim.replace("attack_", "")
        dr.text((cx - cw // 2 + 8, 42), short_nm, fill=(235, 222, 198, 255), font=f_lbl)
        sub_col = (240, 130, 110, 255) if abs(ybot) > 15.0 else (168, 160, 152, 255)
        dr.text((cx - cw // 2 + 8, 60), f"{wh:.0f}u (y={ybot:+.0f})", fill=sub_col, font=f_sm)
        cur_x += cw

    out_path = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    canvas.convert("RGB").save(out_path, "PNG")
    print(f"[OK] Saved unified world-scale audit board: {out_path} ({canvas.size})")


if __name__ == "__main__":
    main()
