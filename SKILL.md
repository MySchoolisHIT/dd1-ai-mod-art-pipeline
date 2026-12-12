---
name: dd1-ai-mod-art-pipeline
description: >-
  End-to-end AI-assisted art, flipbook-style animation, PMA asset packing,
  validation, and Steam Workshop publishing workflow for Darkest Dungeon 1 class
  mods. Activate when creating or reworking DD1 hero sprites, animations, Spine
  2.1.27 flipbooks, VFX/UI/equipment sheets, fixing in-game white halos (PMA),
  or packaging and uploading a DD1 mod to Steam Workshop.
---

# Darkest Dungeon 1 AI-Assisted Mod Art & Animation Pipeline

Reusable production workflow for building or reworking Darkest Dungeon 1 hero class
mods using AI concepting, Seedance-compatible video-to-flipbook loops, multi-item
transparent sprite sheets, strict Premultiplied Alpha (PMA) compositing, Spine 2.1.27
packing, and Steam Workshop publishing.

> **Companion Code/Mechanics KB (External)**: For `.darkest`, Buff, Effect, and 2026
> Build 28385 mechanics syntax and static validation, refer to the separate external
> community repository [Non-night/darkest-dungeon-kb](https://github.com/Non-night/darkest-dungeon-kb)
> (not bundled in this repository).

## 1. Architecture Decision: Flipbook-Style Hybrid Animation

Do not generate true-bone Spine rigs from AI-painted cutouts for `idle`/`combat`/`walk` loops.
Split animations by visual return on effort:

1. **AI Video-to-Flipbook (3 core loops only)**:
   - `idle`: ~30 frames @ 15–28.6 fps (`~1.05s` agile vanilla single-cycle pacing, or `2.0s` for heavy/slow stances), gentle breathing/cloak sway.
   - `combat`: ~16–28 frames (`~0.96s–1.87s` base agile stance; up to `2.0s` for slow/transcendent stances), battle-ready guard stance.
   - `walk`: ~32 frames @ 30 fps (`duration = 1.07s`), single full stride cycle.
2. **Static Cel + `fx_overlay` + Inherited Spine Motion (Attacks & Utility)**:
   - Attack poses (`attack_*`), `defend`, `camp`, and `investigate` use single static poses paired with an animated `fx_overlay` slot fade and inherited DD1 Spine bone `20` motion curves.
   - **Critical**: Keep both `defend` and `death` clips intact inside `defend.skel`.
3. **Resolve (`heroic` / `afflicted`)**:
   - Preserve the existing 3-layer `.skel` and `.atlas` mesh structure; swap only the backing PNG regions cleanly mapped to those atlas coordinates.
4. **Sheet-Batched Small Assets**:
   - Batch VFX (2x2 grid), Lv0-4 weapons (5-column strip), Lv0-4 armours (5-column strip), and halo/crown overlays (2-panel) onto single transparent RGBA generations (`--background transparent`) and slice by alpha-projection valleys.

## 2. Five-Stage Gate Workflow (Budget & Quality Control)

Never burn video or batch-generation budget without passing the prior gate.

### Image vs. Video Provider Policy (Cost Control)
- **Images (Built-In First)**: Default **ALL** concepting, master frames, static attack/utility poses, and UI/keyart generation to a built-in agent `image-generator` (0 external API credits) when available.
- **Video (External API)**: Reserve external image-to-video APIs (Seedance-compatible endpoint configured via `VIDEO_API_BASE` and `VIDEO_API_KEY`, invoked with [seedance_video.py](./scripts/seedance_video.py) or [seedance_video.ps1](./scripts/seedance_video.ps1)) strictly for **image-to-video** generation (`idle`, `combat`, `walk`).
- **External Image Fallback**: Call [ai_image.py](./scripts/ai_image.py) (`IMAGE_API_BASE` + `IMAGE_API_KEY`) when an integrated generator is unavailable/blocked or fails to match an asset requirement after retries, or when true `--background transparent` sheet batching is explicitly desired.

### Gate 0: Backup & Secret Hygiene
1. Copy existing live art from `mod/` to `art_preview/legacy_backup/` before any destructive edit.
2. Read API credentials exclusively from environment variables (`IMAGE_API_BASE`, `IMAGE_API_KEY`, `VIDEO_API_BASE`, `VIDEO_API_KEY`). **Never** hardcode tokens in scripts, configs, prompts, or tracked files.

### Gate 1: Concept & Master Reference Lock (0 Video Spend)
1. Generate 2-3 concept directions and pick one winner.
2. Lock **authentic DD1 miniature proportions (`~3.8–4.1` heads tall)** by calibrating against an **upright official single-frame DD1 hero crop** (e.g., `highwayman` or `musketeer`, extracted with `from_pma()` and rotated upright) paired with costume-only callouts (avoid passing tall realistic full-body drafts as proportion references).
3. Assemble a composite **Master Reference Card** (full-body silhouette + zoomed equipment/head callouts + flat color swatches).
4. Extract a **single-frame** DD1 art-style reference (crop one frame like `idle_000` from a reference hero; never pass a 30-frame spritesheet as a style reference).
5. Design for low-res legibility: bold dark ink outlines, solid pure-black shadow polygons, pitch-black hollow eye sockets, and clear damage silhouettes survive 480p video + 430px downscaling; micro-scratches and fine noise flicker and must be avoided.
6. **Frontend (Image Model) vs. Backend (Code Pipeline) Split**: Image prompts must ONLY govern irreversible geometry, angular linework, proportions, silhouette/shadow cuts, accessories, and margins. **Never** put luminance targets, black-% rules, parchment noise/grime, ground shadows, or palette recolors into image prompts — handle all value grading and grain uniformly in [dd1_grade.py](./scripts/dd1_grade.py).

### Gate 2: Single-Clip End-to-End Proof (`idle` Only)
1. Generate the `idle` master frame on a solid chroma screen chosen by hero palette: `#00FF00` **chroma green** (`--key-color green`, `key_green_smart`) for indigo/purple/cyan-flame heroes, or `#2040FF` **royal blue** (`--key-color blue`, `key_blue_smart`) for green/forest-palette heroes (avoid white backdrops for ivory/white outfits).
2. Run Seedance (`480p`, `5s`, `ratio: "adaptive"`) via [seedance_video.py](./scripts/seedance_video.py) (`--loop-frame`) or [seedance_video.ps1](./scripts/seedance_video.ps1) (`-LoopFrame`) with `first_frame` + `last_frame` set to the same master image for a locked camera seamless loop.
3. Extract frames and chroma-key with [video_to_frames.py](./scripts/video_to_frames.py), verify loop seam, pack PMA `.png`/`.atlas`/`.skel` with [pack_flipbook.py](./scripts/pack_flipbook.py), and inspect the side-by-side preview GIF against an unlit vanilla/Workshop reference hero before generating `combat` or `walk`.

### Gate 3: Full Cast & Poses Board
1. Generate `combat` and `walk` master frames and verify 3/4 en-garde shoulder/off-hand anatomy, handedness, and `>= 12%` chroma margins **before** generating videos.
   - **Anti-Awkward `walk` Master Rule**: **Always** draw the `walk` master frame already **mid-stride** (front foot stepping forward, rear foot pushing off, arms swinging naturally — never start `walk` from a standing idle pose), on a flat chroma background with **no floor shadow**.
2. Generate `combat` and `walk` videos via `seedance-2.5`.
   - **Walk Prompt & Stride Extraction Rule**: Prompt explicitly for `"locked static orthographic 2D game sprite camera, zero zoom, zero pan"` and `"marching in place on a treadmill"` (no floor shadow). Never compress a 5-second clip (3-4 strides) into 1 second: run [find_walk_stride.py](./scripts/find_walk_stride.py) (lower-half 45% L1 difference relative to frame 0, skipping the half-cycle opposite-foot swap) to isolate **one full same-foot stride cycle**, then pass `--start-frame` / `--end-frame` to [video_to_frames.py](./scripts/video_to_frames.py) (`--frames 32 --fps 30`).
3. Generate static skill/utility poses on `3:4` or `4:3` canvases with **>= 12% margins** to avoid clipping weapon tips or capes.
4. Inspect all poses on one combined contact board; specifically check for clipped tips, 3/4 torso sword-hand swaps on deep lunges/thrusts, and rear off-hand shoulder attachment on en-garde stances.

### Gate 4: PMA Pack, Audit, Local Test & Steam Upload
1. **Zero-Torch-Bias Benchmarking**: When auditing colors/values against official DD1 heroes, extract **raw unlit** sprites (`heroes/*/*_A/anim/*.sprite.investigate.png` via `from_pma()`, upright-rotated, excluding `shadow`) rather than lit in-game dungeon screenshots. Official DD1 heroes average ~50–63% near-black ink/shadow coverage (`lum < 25`) and ~27–37 overall luminance.
2. **DD1 Route B Post-Grading Preset Split ([dd1_grade.py](./scripts/dd1_grade.py) / [grade_mod_sprites.py](./scripts/grade_mod_sprites.py))**: Run in straight alpha **before** `to_pma()` (also via `pack_flipbook.py --dd1-grade post_heavy_v2`):
   - **Transparent Sprites & Flipbooks (`post_heavy_v2`)**: Crushes shadows toward DD1 ink density, compresses overly bright midtones/highlights, protects configurable emissive VFX glows, and applies organic parchment grain (`0.08` **frame-locked** across flipbook frames to prevent boiling flicker; `0.12` on static cels). Always skip `floor`, `fx_overlay`, standalone `fx/`, and small `72x72` UI icons.
   - **Full-Scene Covers & Guild Headers (`cover_dd1`)**: Use `cover_dd1` (softer shadow floor) on `preview_icon.png`, `<hero>_guild_header.png`, and keyart banners so foreground characters match sprite darkness without crushing dark background stone/ruins into flat black.
3. Composite shadows/layers in straight alpha (`from_pma()` on any extracted DD1/Workshop shadow assets first), convert every final RGBA sprite sheet and UI texture via `to_pma()` as the last save step.
4. Run [pma_audit.py](./scripts/pma_audit.py) across `mod/`: verify `0.0%` `RGB > Alpha` overflow and `0` zero-alpha non-zero RGB leaks.
5. Regenerate `mod/modfiles.txt` via [update_modfiles.py](./scripts/update_modfiles.py) (excluding `modfiles.txt` and any `starting_save`).
6. Run your mod verifier (`0 errors`), mirror to your local game `mods/` directory (excluding `modfiles.txt`) for live in-game verification, then publish via `_windows\win32\steam_workshop_upload.exe`. Note that `steam_workshop_upload.exe` uploads mod files, `preview_icon.png`, `project.xml`, and change notes only; public Steam Workshop gallery images/GIFs (use clean **solo centered** hero GIFs, not vanilla comparisons) are uploaded on the Workshop web page.

## 3. Non-Negotiable DD1 Engine Invariants (Quick Checklist)

- **Premultiplied Alpha (PMA) Mandatory**: DD1 renders with `GL_ONE, GL_ONE_MINUS_SRC_ALPHA`. Straight-alpha PNGs create bright halos around ink outlines in-game. Every live RGBA PNG must enforce `max(R, G, B) <= Alpha` and `Alpha == 0 => R=G=B=0`.
- **Atlas Size Limit**: Keep packed flipbook PNG dimensions `<= 3072x2048` (e.g., use a 7x4 grid and adjust `--target-h` for wide `combat` frames).
- **Spine 2.1.27 Unified Scale & Anchoring**: Keep `root` scale `1.065`, attachment `sp_scale = 0.645`, anchor feet bottom-band centroid over `floor` (`y = h/2 - 4`), and verify `.skel` output with `spine21.parse()` round-trip.
- **Chroma Key + Despill (`#00FF00` Green / `#2040FF` Blue)**: Choose `#00FF00` green (`--key-color green`) for indigo/purple/cyan-flame heroes or `#2040FF` blue (`--key-color blue`) for green-palette heroes. Always unmix screen color `(obs - (1 - a) * bg) / a`, spill-suppress the key channel, and separate compression holes from intentional costume details.
- **Pillow GIF Palette Safety**: Never call `.convert("P", palette=Image.ADAPTIVE)` directly on an `"RGBA"` Pillow image (it can corrupt palette entries to bright red). Always convert `.convert("RGB").convert("P", palette=Image.ADAPTIVE, ...)` first.
- **Fake Checkerboard Defense**: Always inspect outputs generated with `--background opaque`; strip baked grey/white checkerboards before packing.
- **Steam Workshop Uploader**: Always invoke `<DARKEST_DUNGEON_DIR>\_windows\win32\steam_workshop_upload.exe` from inside `_windows\win32\` (not the outer `_windows\` stub, which fails with missing DLL `0xC0000135`) and pipe `echo.` via `cmd /c "echo. | steam_workshop_upload.exe <project.xml>"` so it exits `0` without hanging on `Press any key to continue`.

## 4. Detailed References & Helper Scripts

- Engine math, PMA audit rules, Spine 2.1.27 contracts, and Workshop upload details: [dd1_engine_pitfalls.md](./docs/dd1_engine_pitfalls.md)
- Prompt construction, reference cards, Seedance 2.5 parameters, stride math, and sheet slicing: [prompt_and_api_playbook.md](./docs/prompt_and_api_playbook.md)
- Engineering retrospective (Chinese): [retrospective_zh.md](./docs/retrospective_zh.md)
- Reusable helpers (in `./scripts/`): [spine21.py](./scripts/spine21.py), [dd1_grade.py](./scripts/dd1_grade.py), [grade_mod_sprites.py](./scripts/grade_mod_sprites.py), [find_walk_stride.py](./scripts/find_walk_stride.py), [seedance_video.py](./scripts/seedance_video.py), [seedance_video.ps1](./scripts/seedance_video.ps1), [ai_image.py](./scripts/ai_image.py), [video_to_frames.py](./scripts/video_to_frames.py), [pack_flipbook.py](./scripts/pack_flipbook.py), [pma_audit.py](./scripts/pma_audit.py), [update_modfiles.py](./scripts/update_modfiles.py)
