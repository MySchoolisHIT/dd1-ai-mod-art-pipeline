# dd1-ai-mod-art-pipeline

[English](./README.md) | [简体中文](./README_zh.md)

An end-to-end, AI-assisted art, **Flipbook-Style** animation, **Premultiplied Alpha (PMA)** asset packing, and **Spine 2.1.27** validation pipeline for **Darkest Dungeon 1** class mods.

This toolkit bridges the gap between raw AI image/video generation and Darkest Dungeon 1's strict 2016 rendering pipeline—solving white outline halos, frantic multi-stride AI walk videos, 480p texture boiling, proportion drift, and binary `.skel` packaging.

> **Scope & Honesty**: This pipeline does **not** magically turn AI generations into master-level hand-drawn animation. It enforces strict game-engine compliance, consistent ~3.9-head proportions, clean stride loops, zero-halo PMA textures, and budget-controlled iteration gates. Always disclose AI assistance transparently when publishing mods.

---

## Key Features

- **Hybrid Flipbook Architecture**: Uses AI image-to-video only where motion matters most (`idle`, `combat`, `walk`), paired with crisp static cels + single-source `.fx` + Spine bone `20` motion curves on one-shot attacks and empirically verified **static `dur = 0.000s` `defend` poses (`bones: []`)** matching 18/18 official DD1 heroes (eliminating looped mid-dodge jitter).
- **Strict PMA Math & Zero-Tolerance Audit**: Converts straight-alpha spritesheets cleanly to Premultiplied Alpha (`max(R,G,B) <= Alpha`, zero RGB leaks where `Alpha == 0`) with `pma_audit.py` and `from_pma()` un-premultiplication before compositing.
- **Single-Stride Walk Extraction**: `find_walk_stride.py` computes lower-body L1 luminance curves (filtering flat peak plateaus and alpha-weighting RGBA cuts) to skip half-cycle opposite-foot swaps and isolate exactly one full same-foot stride cycle from multi-cycle AI videos.
- **Anatomical World-Scale Parity, `x = 0` Alignment & Adaptive Grading**: `audit_world_scales.py` aligns all animations on one shared flush floor (`y_bot = 0.0u`, configurable via `--y-offset`) anchored by **anatomical skull-to-sole height** (preventing tall hats/collars/polearms from shrinking the body) and flags horizontal `x_ft` drift relative to Spine `x = 0` (`floor` origin), while `dd1_grade.py` + `grade_compare_board.py` provide 5+1 bimodal grading presets with emissive glow protection and frame-locked grain.
- **Pure-Python Spine 2.1.27 `.skel` Binary Packer & Multi-Mode Support**: Reads, validates, and writes Spine 2.1.x `.skel` flipbook binaries with `spine21.py` round-trip verification, automatic `<= 3072x2048` atlas auto-fit, and zero-new-PNG auxiliary mode aliases.
- **Provider-Agnostic Helpers + AI Agent Skill**: Ready to run standalone from CLI (including `ai_image.py --check-models` capability probing) or drop directly into AI coding agents (`SKILL.md`).

---

## Architecture Overview

### 1. Five-Stage Gate Workflow (Cost & Quality Control)
1. **Gate 0 — Backup & Secrets**: Back up live `mod/` art; load API credentials strictly from environment variables.
2. **Gate 1 — Concept & Master Reference Lock (0 Video Spend)**: Calibrate ~3.8–4.1 head DD1 proportions against a single upright unlit vanilla sprite (`from_pma()`), build a composite Master Reference Card, and lock a single-frame art style reference.
3. **Gate 2 — Single-Clip Proof (`idle` Only)**: Generate one looped `idle` video (with right-facing gaze lock), chroma-key, pack PMA `.png`/`.atlas`/`.skel`, and verify against an unlit reference hero before spending video credits on `combat` or `walk`.
4. **Gate 3 — Full Cast & Unified Scale Audit**: Verify `combat` and mid-stride `walk` master frames (handedness, shoulder anatomy, finger count, `>= 12%` margins), inspect all static skill poses on one contact board, and run `audit_world_scales.py` on one shared flush floor (`y_bot = 0.0u`, anatomical skull-to-sole parity, and horizontal `x = 0` `x_ft` alignment).
5. **Gate 4 — Adaptive Grade, PMA Pack, Audit & Ship**: Pick presets with `recommend_dd1_preset()` + `grade_compare_board.py` (never double-crushing dark palettes/covers), preserve official vanilla Resolve halos/crowns by default, derive 4 distinct `_A/_B/_C/_D` skins, run `pma_audit.py` (`0` failures), separate clean Workshop `mod/` (`modfiles.txt`, 0 `starting_save/`, `Short <= 255B`, `Desc < 8,000B`, no inline `[code]` tags) from local `mods/<Mod>/` playtests and external `<Mod>_workshop_gallery/` (`1920x1080`, `< 2 MB` per PNG/GIF, dev flags stripped), then publish via Steam Workshop.

### 2. Frontend vs. Backend Responsibility Split

| Layer | Owns | Examples |
| :--- | :--- | :--- |
| **Image Prompt (Frontend)** | Irreversible geometry & framing | ~3.9-head proportions, angular dip-pen ink cuts, mid-stride pose, weapon handedness, `>= 12%` chroma padding, **no floor shadow** |
| **Python Pipeline (Backend)** | Deterministic grading, rigging & compliance | Shadow density crushing (`dd1_grade.py`), frame-locked parchment grain, emissive glow preservation, height normalization, feet anchoring, `to_pma()` |

---

## Repository Structure & Scripts

```text
dd1-ai-mod-art-pipeline/
├── SKILL.md                        # AI Agent Skill entrypoint (Antigravity / Claude Code / Codex / Cursor)
├── README.md                       # English documentation
├── README_zh.md                    # Chinese documentation
├── LICENSE                         # MIT License (Copyright (c) 2026 BellaCiao)
├── requirements.txt                # Pillow, numpy, requests
├── .env.example                    # Safe environment variable template
├── docs/
│   ├── dd1_engine_pitfalls.md      # PMA math, Spine 2.1.27 contracts, atlas limits, Workshop CLI pitfalls
│   ├── prompt_and_api_playbook.md  # Reference locking, stride math, sheet slicing, anti-slop checklist
│   └── retrospective_zh.md         # Candid Chinese engineering retrospective
├── scripts/
│   ├── video_to_frames.py          # FFmpeg extract + smart green/blue chroma key + palette-safe despill + pad_on_chroma
│   ├── find_walk_stride.py         # Lower-body L1 valley analyzer (plateau-safe, RGBA-aware) for 1 full stride cycle
│   ├── pack_flipbook.py            # Normalize, flush floor anchor (--y-offset), 3072x2048 auto-fit, pack PMA/.atlas/.skel
│   ├── audit_world_scales.py       # Unified Spine 2.1.27 world-scale, floor & x=0 horizontal alignment audit board
│   ├── dd1_grade.py                # Straight-alpha 5+1 bimodal grading presets + recommend_dd1_preset + frame-locked grain
│   ├── grade_compare_board.py      # Side-by-side grading preset comparison over a real dungeon backdrop
│   ├── grade_mod_sprites.py        # Idempotent per-skin batch grader (defaults --skins A) & optional covers
│   ├── pma_audit.py                # Zero-tolerance PMA verifier for all RGBA PNGs under mod/
│   ├── spine21.py                  # Minimal Spine 2.1.x binary .skel parser/serializer & round-trip verifier
│   ├── update_modfiles.py          # Regenerates sorted UTF-8 (no BOM, LF) modfiles.txt excluding starting_save & .log
│   ├── ai_image.py                 # Provider-agnostic OpenAI-compatible /v1/images helper (+ --check-models)
│   ├── seedance_video.py           # Cross-platform Seedance-compatible image-to-video task runner
│   └── seedance_video.ps1          # Windows PowerShell Seedance-compatible image-to-video runner
└── tests/
    └── test_pipeline_smoke.py      # Self-contained synthetic smoke tests (offline, zero external assets)
```

### Common CLI Commands

```bash
# 1. Extract all raw frames & find a single clean walk stride cycle
python scripts/video_to_frames.py --video path/to/walk.mp4 --frames 32 --fps 30 --key-color green
python scripts/find_walk_stride.py --frames-dir path/to/frames_all
python scripts/video_to_frames.py --video path/to/walk.mp4 --start-frame 0 --end-frame 31 --frames 32 --fps 30 --prefix walk --key-color green

# 2. Pack matted frames into PMA spritesheet + .atlas + Spine 2.1.27 .skel (with Route B grading)
python scripts/pack_flipbook.py \
  --frames-dir path/to/frames_cut \
  --anim walk \
  --hero my_hero \
  --out-mod path/to/mod \
  --ref-skel path/to/template_flipbook.skel \
  --duration 1.07 \
  --target-h 430 \
  --dd1-grade post_heavy_v2 \
  --emissive-hue cool_cyan \
  --preview-gif path/to/walk_preview.gif

# 3. Batch-grade existing hero skins & covers idempotently from backup
python scripts/grade_mod_sprites.py --mod-root path/to/mod --hero my_hero --preset post_heavy_v2 --include-covers

# 4. Audit every RGBA PNG for strict PMA compliance (must exit 0)
python scripts/pma_audit.py --mod-root path/to/mod

# 5. Verify Spine .skel round-trip integrity & regenerate modfiles.txt
python scripts/spine21.py "path/to/mod/heroes/my_hero/anim/*.skel"
python scripts/update_modfiles.py --mod-root path/to/mod
```

---

## Quickstart

### Prerequisites
- **Python 3.10+** (tested on Python 3.12)
- **FFmpeg** on `PATH` (required by `video_to_frames.py` when extracting `.mp4` videos)

### Setup & Smoke Tests

```bash
git clone https://github.com/<your-username>/dd1-ai-mod-art-pipeline.git
cd dd1-ai-mod-art-pipeline
pip install -r requirements.txt

# Run the offline synthetic smoke test suite (no game files or API keys needed)
python -m unittest discover -s tests -v
```

### Configuring External APIs (Optional)
If you use `scripts/ai_image.py` or `scripts/seedance_video.py` / `.ps1`, copy `.env.example` and export your environment variables (never commit `.env` or API keys):

```bash
cp .env.example .env
# Set IMAGE_API_BASE, IMAGE_API_KEY, VIDEO_API_BASE, VIDEO_API_KEY in your shell
```

---

## Using as an AI Agent Skill

This repository includes a standard [SKILL.md](./SKILL.md) at the root. You can drop or symlink the entire folder into your coding agent's skills directory (for example, `~/.gemini/config/skills/dd1-ai-mod-art-pipeline`, `~/.claude/skills/`, or `.agents/skills/`) so the agent automatically follows the 5-stage gate workflow, engine invariants, and scripts.

---

## Companion Ecosystem

- **Darkest Dungeon 1 Code & Mechanics KB**: This repository focuses strictly on **art, animation, PMA packing, and Workshop upload tooling**. For `.darkest` syntax, Buff/Effect semantics, Build 28385 (2026) features, and static config validation, see the separate external repository [Non-night/darkest-dungeon-kb](https://github.com/Non-night/darkest-dungeon-kb) (not bundled here; refer to its repository for its own license/terms).

---

## Further Reading

- [Engine Pitfalls & Packing Contracts](./docs/dd1_engine_pitfalls.md) — PMA math, dual chroma-key despill, Spine 2.1.27 scale/anchoring, `defend`/`death` dual clips, and Steam Workshop CLI gotchas.
- [Prompting, Reference Locking & API Playbook](./docs/prompt_and_api_playbook.md) — Gate 1 blueprints, canvas padding, weapon handedness locking, Seedance parameters, and transparent grid slicing.
- [工程复盘 (Chinese Retrospective)](./docs/retrospective_zh.md) — Honest lessons learned on hybrid flipbooks, unlit benchmarking, and AI art boundaries.

---

## Legal, IP & AI Disclosure

- **License**: Released under the [MIT License](./LICENSE) (`Copyright (c) 2026 BellaCiao`).
- **No Game Assets Included**: This repository contains zero Darkest Dungeon 1 game files, zero third-party mod files, and zero copyrighted character assets.
- **Unofficial Tooling**: Not affiliated with, endorsed by, or associated with Red Hook Studios.
- **Community Etiquette**: When publishing AI-assisted mods to Steam Workshop, disclose AI tool usage clearly up front in your mod description.
