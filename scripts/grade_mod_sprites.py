"""Hero-agnostic DD1 Route B grading batch tool for mod spritesheets and optional covers.

Idempotently backs up each specified skin's `anim/*.png` (and optional cover assets) before grading,
reads from each skin's pristine backup so repeated runs never double-grade or overwrite distinct
`_B/_C/_D` palette variants (pass `--sync-to-skins` only when mirroring `_A` intentionally),
skips `floor` and `fx_overlay` atlas regions, uses frame-locked grain on flipbooks (>4 regions),
and converts final sheets back to strict PMA (`to_pma()`).
"""
import argparse
import glob
import os
import shutil
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(__file__))
from dd1_grade import EMISSIVE_HUES, PRESETS, apply_dd1_grade, make_locked_grain
from video_to_frames import from_pma, to_pma


def parse_atlas_strict(path):
    """Parse libgdx .atlas and verify regions have rotate: false."""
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
            rot = d.get("rotate", "false").strip().lower()
            if rot != "false":
                raise RuntimeError(f"Unsupported rotate={rot} in {path} region {name}")
            x, y = [int(z.strip()) for z in d["xy"].split(",")]
            w, h = [int(z.strip()) for z in d["size"].split(",")]
            out[name] = (x, y, w, h)
    return out


def ensure_anim_backup(skin_anim, backup_anim):
    if os.path.isdir(backup_anim) and glob.glob(os.path.join(backup_anim, "*.png")):
        return
    os.makedirs(backup_anim, exist_ok=True)
    srcs = sorted(glob.glob(os.path.join(skin_anim, "*.png")))
    if not srcs:
        raise SystemExit(f"No PNGs found in {skin_anim}")
    for p in srcs:
        shutil.copy2(p, os.path.join(backup_anim, os.path.basename(p)))
    print(f"Backed up {len(srcs)} anim PNGs to {backup_anim}")


def grade_skin_anim(hero, hero_dir, anim_dir, skin, backup_root, preset, protect, emissive_hue, sync_targets=None):
    """Grade one skin's anim spritesheets from its own pristine backup, optionally syncing to other skins."""
    skin_anim = os.path.join(hero_dir, f"{hero}_{skin}", "anim")
    backup_anim = os.path.join(backup_root, f"{hero}_{skin}", "anim")
    ensure_anim_backup(skin_anim, backup_anim)

    cfg = PRESETS[preset]
    src_pngs = sorted(glob.glob(os.path.join(backup_anim, "*.png")))
    for src_p in src_pngs:
        fn = os.path.basename(src_p)
        stem = os.path.splitext(fn)[0]
        atlas_p = os.path.join(anim_dir, f"{stem}.atlas")
        if not os.path.exists(atlas_p):
            raise RuntimeError(f"Missing paired atlas: {atlas_p}")

        regs = parse_atlas_strict(atlas_p)
        char_regs = [(n, r) for n, r in regs.items() if n not in ("floor", "fx_overlay")]
        with Image.open(src_p) as raw_im:
            straight_sheet = from_pma(raw_im.convert("RGBA"))
        out_sheet = straight_sheet.copy()

        if cfg is not None and char_regs:
            is_flipbook = len(char_regs) > 4
            if is_flipbook:
                max_w = max(r[2] for _, r in char_regs)
                max_h = max(r[3] for _, r in char_regs)
                locked_grain = make_locked_grain(max_h, max_w, seed=42)
                g_str = cfg["anim_grain"]
            else:
                locked_grain = None
                g_str = cfg["static_grain"]

            for _, (x, y, w, h) in char_regs:
                crop = straight_sheet.crop((x, y, x + w, y + h))
                lg = locked_grain[:h, :w] if locked_grain is not None else None
                graded = apply_dd1_grade(
                    crop,
                    preset=preset,
                    grain_strength=g_str,
                    locked_grain=lg,
                    protect_emissive=protect,
                    emissive_hue=emissive_hue,
                    seed=42,
                )
                out_sheet.paste(graded, (x, y))

        dst_skin = os.path.join(skin_anim, fn)
        to_pma(out_sheet).save(dst_skin)
        if sync_targets:
            for suf in sync_targets:
                dst_s = os.path.join(hero_dir, f"{hero}_{suf}", "anim", fn)
                os.makedirs(os.path.dirname(dst_s), exist_ok=True)
                shutil.copy2(dst_skin, dst_s)
            print(f"Graded {fn} ({len(char_regs)} regions) -> skins {skin} synced to {','.join(sync_targets)}")
        else:
            print(f"Graded {fn} ({len(char_regs)} regions) -> skin {skin}")


def main():
    ap = argparse.ArgumentParser(description="Apply DD1 Route B grading to hero anim spritesheets (and optional covers).")
    ap.add_argument("--mod-root", required=True, help="Path to mod root directory")
    ap.add_argument("--hero", required=True, help="Hero identifier (e.g., my_hero)")
    ap.add_argument("--skins", nargs="+", default=["A"], help="Hero palette suffixes to grade independently (default: A)")
    ap.add_argument("--sync-to-skins", action="store_true", help="Copy graded first skin sheets onto remaining --skins instead of grading each independently")
    ap.add_argument("--preset", choices=list(PRESETS.keys()), default="post_heavy_v2", help="Grading preset for sprites (default: post_heavy_v2)")
    ap.add_argument("--backup-dir", default=None, help="Backup directory (default: <mod-root>/../art_preview/pre_dd1_grade_backup/<hero>)")
    ap.add_argument("--include-covers", action="store_true", help="Also grade preview_icon.png and <hero>_guild_header.png using cover_dd1")
    ap.add_argument("--no-emissive-protect", action="store_true", help="Disable emissive VFX hue protection during grading")
    ap.add_argument("--emissive-hue", choices=list(EMISSIVE_HUES), default="none", help="Emissive VFX hue preset to protect from grading (default: none)")
    a = ap.parse_args()

    mod_root = os.path.abspath(a.mod_root)
    hero_dir = os.path.join(mod_root, "heroes", a.hero)
    anim_dir = os.path.join(hero_dir, "anim")
    backup_root = os.path.abspath(a.backup_dir) if a.backup_dir else os.path.abspath(os.path.join(mod_root, "..", "art_preview", "pre_dd1_grade_backup", a.hero))
    protect = not a.no_emissive_protect

    if a.sync_to_skins:
        grade_skin_anim(a.hero, hero_dir, anim_dir, a.skins[0], backup_root, a.preset, protect, a.emissive_hue, sync_targets=a.skins[1:])
    else:
        for suf in a.skins:
            grade_skin_anim(a.hero, hero_dir, anim_dir, suf, backup_root, a.preset, protect, a.emissive_hue)

    if a.include_covers:
        backup_cover = os.path.join(backup_root, "cover")
        os.makedirs(backup_cover, exist_ok=True)
        cover_targets = [
            ("preview_icon.png", os.path.join(mod_root, "preview_icon.png")),
            (f"{a.hero}_guild_header.png", os.path.join(hero_dir, f"{a.hero}_guild_header.png")),
        ]
        for cname, dst_p in cover_targets:
            if not os.path.exists(dst_p):
                continue
            b_p = os.path.join(backup_cover, cname)
            if not os.path.exists(b_p):
                shutil.copy2(dst_p, b_p)
            raw = Image.open(b_p)
            was_rgba = raw.mode == "RGBA"
            straight = from_pma(raw) if was_rgba else raw.convert("RGBA")
            graded = apply_dd1_grade(straight, preset="cover_dd1", grain_strength=0.10, protect_emissive=protect, emissive_hue=a.emissive_hue)
            out_im = to_pma(graded) if was_rgba else graded.convert("RGB")
            out_im.save(dst_p, optimize=True)
            print(f"Graded cover {cname} (mode={out_im.mode}, preset=cover_dd1)")


if __name__ == "__main__":
    main()
