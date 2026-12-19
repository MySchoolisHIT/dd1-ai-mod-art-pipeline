"""Self-contained synthetic smoke tests for dd1-ai-mod-art-pipeline.

Runs completely offline with zero external game assets or API calls.
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPTS_DIR = os.path.join(REPO_ROOT, "scripts")
sys.path.insert(0, SCRIPTS_DIR)

import dd1_grade
import spine21
import video_to_frames


def make_minimal_skel_bytes():
    """Construct a minimal valid Spine 2.1.27 flipbook template skeleton."""
    tpl = {
        "hash": "synthetic-template",
        "version": "2.1.27",
        "width": 200.0,
        "height": 300.0,
        "nonessential": False,
        "bones": [
            {
                "name": "root",
                "parent": -1,
                "x": 0.0,
                "y": 0.0,
                "sx": 1.065,
                "sy": 1.065,
                "rot": 0.0,
                "len": 0.0,
                "flipx": False,
                "flipy": False,
                "iscale": True,
                "irot": False,
            }
        ],
        "ik": [],
        "slots": [
            {
                "name": "floor",
                "bone": 0,
                "color": -1,
                "attachment": "floor",
                "additive": False,
            }
        ],
        "default_skin": [],
        "skins": [],
        "events": [],
        "animations": [],
    }
    return spine21.dump(tpl)


class PipelineSmokeTests(unittest.TestCase):
    def test_pma_roundtrip_and_invariants(self):
        arr = np.zeros((32, 32, 4), dtype=np.uint8)
        arr[4:28, 4:28] = [200, 120, 60, 128]
        arr[0:4, 0:4] = [255, 255, 255, 0]  # non-zero RGB in zero-alpha region
        straight = Image.fromarray(arr, "RGBA")

        pma = video_to_frames.to_pma(straight)
        p_arr = np.asarray(pma, dtype=np.uint8)
        r, g, b, a = p_arr[..., 0], p_arr[..., 1], p_arr[..., 2], p_arr[..., 3]
        self.assertEqual(int(((r > a) | (g > a) | (b > a)).sum()), 0)
        self.assertEqual(int(((a == 0) & ((r > 0) | (g > 0) | (b > 0))).sum()), 0)

        recovered = np.asarray(video_to_frames.from_pma(pma), dtype=np.int16)
        self.assertLessEqual(int(np.abs(recovered[10, 10, :3] - np.array([200, 120, 60])).max()), 2)

    def test_pma_audit_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            valid_img = video_to_frames.to_pma(Image.new("RGBA", (16, 16), (180, 90, 40, 100)))
            valid_path = os.path.join(tmp, "valid.png")
            valid_img.save(valid_path)

            res_ok = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS_DIR, "pma_audit.py"), "--mod-root", tmp, "--quiet"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_ok.returncode, 0, res_ok.stdout + res_ok.stderr)

            bad_path = os.path.join(tmp, "bad.png")
            Image.new("RGBA", (16, 16), (220, 220, 220, 50)).save(bad_path)
            res_bad = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS_DIR, "pma_audit.py"), "--mod-root", tmp, "--quiet"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_bad.returncode, 1)
            self.assertIn("bad.png", res_bad.stdout)

    def test_chroma_key_green_and_blue(self):
        # Green screen with purple/indigo foreground rectangle
        g_img = Image.new("RGB", (96, 96), (0, 255, 0))
        ImageDraw.Draw(g_img).rectangle((28, 20, 68, 80), fill=(90, 40, 170))
        g_cut = video_to_frames.key_green_smart(g_img)
        g_arr = np.asarray(g_cut)
        self.assertEqual(int(g_arr[5, 5, 3]), 0)
        self.assertEqual(int(g_arr[48, 48, 3]), 255)

        # Royal blue screen with green/gold foreground rectangle
        bg_blue = np.array([32.0, 64.0, 255.0], dtype=np.float32)
        b_img = Image.new("RGB", (96, 96), (32, 64, 255))
        ImageDraw.Draw(b_img).rectangle((28, 20, 68, 80), fill=(60, 150, 70))
        b_cut = video_to_frames.key_blue_smart(b_img, bg_blue)
        b_arr = np.asarray(b_cut)
        self.assertEqual(int(b_arr[5, 5, 3]), 0)
        self.assertEqual(int(b_arr[48, 48, 3]), 255)

    def test_dd1_grade_presets_and_emissive(self):
        im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(im)
        # Dark cloth / shadow midtone patch
        draw.rectangle((6, 6, 30, 58), fill=(55, 50, 48, 255))
        # Bright cyan emissive patch
        draw.rectangle((36, 16, 56, 48), fill=(40, 225, 255, 255))

        grain = dd1_grade.make_locked_grain(64, 64, seed=42)
        for preset in ("dark_lift", "dark_preserve", "subtle", "balanced", "post_heavy_v2", "cover_dd1", "none"):
            out = dd1_grade.apply_dd1_grade(
                im,
                preset=preset,
                grain_strength=0.08 if preset != "none" else 0.0,
                locked_grain=grain,
                protect_emissive=True,
                emissive_hue="cool_cyan",
            )
            self.assertEqual(out.size, (64, 64))
            self.assertEqual(out.mode, "RGBA")

        stats = dd1_grade.measure_luminance_stats(im)
        self.assertIn("mean", stats)
        self.assertIn("p50", stats)
        self.assertIn(dd1_grade.recommend_dd1_preset(im), dd1_grade.PRESETS)

        graded = np.asarray(
            dd1_grade.apply_dd1_grade(
                im,
                preset="post_heavy_v2",
                grain_strength=0.08,
                locked_grain=grain,
                protect_emissive=True,
                emissive_hue="cool_cyan",
            )
        )
        # Shadow patch should be noticeably crushed darker than input 55
        self.assertLess(int(graded[20, 18, 0]), 40)
        # Cyan emissive core should remain bright/protected
        self.assertGreater(int(graded[32, 46, 2]), 220)

        # Warm gold & none hue presets should also run cleanly
        out_gold = dd1_grade.apply_dd1_grade(im, preset="post_heavy_v2", emissive_hue="warm_gold")
        out_none = dd1_grade.apply_dd1_grade(im, preset="post_heavy_v2", emissive_hue="none")
        self.assertEqual(out_gold.mode, "RGBA")
        self.assertEqual(out_none.mode, "RGBA")

    def test_spine21_roundtrip_and_pack_flipbook(self):
        raw_skel = make_minimal_skel_bytes()
        parsed = spine21.parse(raw_skel)
        self.assertEqual(spine21.dump(parsed), raw_skel)

        with tempfile.TemporaryDirectory() as tmp:
            ref_skel = os.path.join(tmp, "template.skel")
            with open(ref_skel, "wb") as fh:
                fh.write(raw_skel)

            # Verify spine21.py CLI on template skel
            res_skel = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS_DIR, "spine21.py"), ref_skel],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_skel.returncode, 0, res_skel.stdout + res_skel.stderr)

            frames_dir = os.path.join(tmp, "frames_cut")
            os.makedirs(frames_dir, exist_ok=True)
            for k in range(6):
                fr = Image.new("RGBA", (120, 220), (0, 0, 0, 0))
                d = ImageDraw.Draw(fr)
                shift = int(round(3 * math.sin(2 * math.pi * k / 6.0)))
                d.rectangle((40 + shift, 20, 80 + shift, 200), fill=(110, 95, 90, 255))
                d.rectangle((50 + shift, 35, 70 + shift, 60), fill=(40, 220, 245, 255))
                fr.save(os.path.join(frames_dir, f"idle_{k:03d}.png"))

            mod_dir = os.path.join(tmp, "mod")
            preview_gif = os.path.join(tmp, "idle_preview.gif")
            res_pack = subprocess.run(
                [
                    sys.executable,
                    os.path.join(SCRIPTS_DIR, "pack_flipbook.py"),
                    "--frames-dir",
                    frames_dir,
                    "--anim",
                    "idle",
                    "--hero",
                    "test_hero",
                    "--out-mod",
                    mod_dir,
                    "--ref-skel",
                    ref_skel,
                    "--duration",
                    "1.0",
                    "--target-h",
                    "430",
                    "--dd1-grade",
                    "post_heavy_v2",
                    "--preview-gif",
                    preview_gif,
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_pack.returncode, 0, res_pack.stdout + res_pack.stderr)

            hero_dir = os.path.join(mod_dir, "heroes", "test_hero")
            out_png = os.path.join(hero_dir, "test_hero_A", "anim", "test_hero.sprite.idle.png")
            out_atlas = os.path.join(hero_dir, "anim", "test_hero.sprite.idle.atlas")
            out_skel = os.path.join(hero_dir, "anim", "test_hero.sprite.idle.skel")
            for p in (out_png, out_atlas, out_skel, preview_gif):
                self.assertTrue(os.path.isfile(p), f"Missing output: {p}")

            # Packed mod must pass pma_audit.py and spine21.py
            res_audit = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS_DIR, "pma_audit.py"), "--mod-root", mod_dir, "--quiet"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_audit.returncode, 0, res_audit.stdout + res_audit.stderr)

            res_skel2 = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS_DIR, "spine21.py"), out_skel],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_skel2.returncode, 0, res_skel2.stdout + res_skel2.stderr)

            # Default --y-offset 0.0 must place frame soles flush at Spine world y_bot == 0.0u
            with open(out_skel, "rb") as fh:
                parsed_out = spine21.parse(fh.read())
            att0 = parsed_out["default_skin"][1][1][0][1]
            self.assertAlmostEqual(att0["y"] - att0["h"] / 2.0, 0.0, places=3)

            # Unified world-scale audit board CLI must succeed on the packed mod
            audit_board = os.path.join(tmp, "world_scale_audit.png")
            res_scale = subprocess.run(
                [
                    sys.executable,
                    os.path.join(SCRIPTS_DIR, "audit_world_scales.py"),
                    "--mod-root",
                    mod_dir,
                    "--id",
                    "test_hero",
                    "--out",
                    audit_board,
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_scale.returncode, 0, res_scale.stdout + res_scale.stderr)
            self.assertIn("x_ft=", res_scale.stdout)
            self.assertIn("x_cx=", res_scale.stdout)
            self.assertTrue(os.path.isfile(audit_board))

    def test_audit_world_scales_warns_on_horizontal_shift(self):
        raw_skel = make_minimal_skel_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            ref_skel = os.path.join(tmp, "template.skel")
            with open(ref_skel, "wb") as fh:
                fh.write(raw_skel)

            frames_dir = os.path.join(tmp, "frames_cut")
            os.makedirs(frames_dir, exist_ok=True)
            for k in range(3):
                fr = Image.new("RGBA", (120, 220), (0, 0, 0, 0))
                ImageDraw.Draw(fr).rectangle((40, 20, 80, 200), fill=(110, 95, 90, 255))
                fr.save(os.path.join(frames_dir, f"frame_{k:03d}.png"))

            mod_dir = os.path.join(tmp, "mod")
            for anim in ("idle", "walk"):
                res_pack = subprocess.run(
                    [
                        sys.executable,
                        os.path.join(SCRIPTS_DIR, "pack_flipbook.py"),
                        "--frames-dir",
                        frames_dir,
                        "--anim",
                        anim,
                        "--hero",
                        "test_hero",
                        "--out-mod",
                        mod_dir,
                        "--ref-skel",
                        ref_skel,
                        "--duration",
                        "1.0",
                        "--target-h",
                        "430",
                    ],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res_pack.returncode, 0, res_pack.stdout + res_pack.stderr)

            # Shift walk's primary region attachment horizontally by +25u
            walk_skel = os.path.join(mod_dir, "heroes", "test_hero", "anim", "test_hero.sprite.walk.skel")
            with open(walk_skel, "rb") as fh:
                data = spine21.parse(fh.read())
            for _, atts in data["default_skin"]:
                for aname, att in atts:
                    if aname != "floor" and att.get("type", 0) == spine21.A_REGION:
                        att["x"] += 25.0
            with open(walk_skel, "wb") as fh:
                fh.write(spine21.dump(data))

            audit_board = os.path.join(tmp, "x_align_audit.png")
            res_scale = subprocess.run(
                [
                    sys.executable,
                    os.path.join(SCRIPTS_DIR, "audit_world_scales.py"),
                    "--mod-root",
                    mod_dir,
                    "--id",
                    "test_hero",
                    "--out",
                    audit_board,
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_scale.returncode, 0, res_scale.stdout + res_scale.stderr)
            self.assertIn("[WARN: x_ft=", res_scale.stdout)
            self.assertTrue(os.path.isfile(audit_board))

    def test_find_walk_stride_synthetic(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Oscillate a lower-half bar with period 30 frames (half-stride swap at frame 15, full return at frame 30)
            for t in range(60):
                im = Image.new("L", (64, 64), 20)
                d = ImageDraw.Draw(im)
                offset = int(round(12 * math.sin(2.0 * math.pi * t / 30.0)))
                d.rectangle((26 + offset, 40, 36 + offset, 60), fill=220)
                im.save(os.path.join(tmp, f"f_{t + 1:04d}.png"))

            report_path = os.path.join(tmp, "stride.txt")
            res = subprocess.run(
                [
                    sys.executable,
                    os.path.join(SCRIPTS_DIR, "find_walk_stride.py"),
                    "--frames-dir",
                    tmp,
                    "--out-report",
                    report_path,
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("chosen_end_frame=30", res.stdout)
            self.assertTrue(os.path.isfile(report_path))

    def test_update_modfiles_exclusions(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "heroes", "test_hero"), exist_ok=True)
            os.makedirs(os.path.join(tmp, "starting_save"), exist_ok=True)
            with open(os.path.join(tmp, "heroes", "test_hero", "b.txt"), "w", encoding="utf-8") as fh:
                fh.write("hello")
            with open(os.path.join(tmp, "a.txt"), "w", encoding="utf-8") as fh:
                fh.write("abc")
            with open(os.path.join(tmp, "starting_save", "persist.game.json"), "w", encoding="utf-8") as fh:
                fh.write("{}")
            with open(os.path.join(tmp, "modfiles.txt"), "w", encoding="utf-8") as fh:
                fh.write("stale")

            res = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS_DIR, "update_modfiles.py"), "--mod-root", tmp],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            with open(os.path.join(tmp, "modfiles.txt"), "rb") as fh:
                raw = fh.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
            self.assertNotIn(b"\r\n", raw)
            lines = raw.decode("utf-8").splitlines()
            self.assertEqual(lines, ["a.txt 3", "heroes/test_hero/b.txt 5"])

    def test_api_helpers_dry_run_and_help(self):
        env = os.environ.copy()
        env["IMAGE_API_BASE"] = "https://example.invalid"
        env["IMAGE_API_KEY"] = "dummy-key"
        env["VIDEO_API_BASE"] = "https://example.invalid"
        env["VIDEO_API_KEY"] = "dummy-key"

        res_help = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS_DIR, "ai_image.py"), "--help"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(res_help.returncode, 0, res_help.stdout + res_help.stderr)

        res_models = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS_DIR, "ai_image.py"), "--check-models", "--dry-run"],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(res_models.returncode, 0, res_models.stdout + res_models.stderr)
        self.assertIn("/v1/models", res_models.stdout)

        with tempfile.TemporaryDirectory() as tmp:
            img_path = os.path.join(tmp, "master.png")
            Image.new("RGB", (64, 64), (0, 255, 0)).save(img_path)

            res_img = subprocess.run(
                [
                    sys.executable,
                    os.path.join(SCRIPTS_DIR, "ai_image.py"),
                    "--prompt",
                    "test prompt",
                    "--out",
                    os.path.join(tmp, "out.png"),
                    "--dry-run",
                ],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(res_img.returncode, 0, res_img.stdout + res_img.stderr)

            vid_dir = os.path.join(tmp, "vid_out")
            res_vid = subprocess.run(
                [
                    sys.executable,
                    os.path.join(SCRIPTS_DIR, "seedance_video.py"),
                    "--image",
                    img_path,
                    "--prompt",
                    "subtle breathing",
                    "--out-dir",
                    vid_dir,
                    "--loop-frame",
                    "--dry-run",
                ],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(res_vid.returncode, 0, res_vid.stdout + res_vid.stderr)
            with open(os.path.join(vid_dir, "payload.json"), encoding="utf-8") as fh:
                payload = json.load(fh)
            roles = [item.get("role") for item in payload.get("content", []) if item.get("type") == "image_url"]
            self.assertEqual(roles, ["first_frame", "last_frame"])


if __name__ == "__main__":
    unittest.main()
