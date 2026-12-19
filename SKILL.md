---
name: dd1-ai-mod-art-pipeline
description: >-
  End-to-end AI-assisted art, hybrid flipbook animation, PMA asset packing,
  validation, and Steam Workshop publishing workflow for Darkest Dungeon 1 class
  mods. Activate when creating or reworking DD1 hero sprites, animations, Spine
  2.1.27 flipbooks, VFX/UI/equipment sheets, fixing in-game white halos (PMA),
  or packaging and uploading a DD1 mod to Steam Workshop.
---

# Darkest Dungeon 1 AI-Assisted Mod Art & Animation Pipeline

Reusable production workflow for building or reworking Darkest Dungeon 1 class mods using AI concepting, image-to-video flipbook loops (`VIDEO_API_BASE` / `VIDEO_API_KEY`), `#00FF00` chroma-screen batched sprite sheets, strict Premultiplied Alpha (PMA) compositing, Spine 2.1.27 packing, and Steam Workshop publishing.

> **Companion Code/Mechanics KB (External)**: For `.darkest`, Buff, Effect, and 2026 Build 28385 mechanics syntax and static validation, refer to the separate external community repository [Non-night/darkest-dungeon-kb](https://github.com/Non-night/darkest-dungeon-kb) (not bundled in this repository).

## 1. Architecture: Hybrid Flipbook + Motion-Cel Animation

Do not generate bone-cutout Spine rigs from AI paintings for loops — and never fall back to pure Spine bone rigs when an I2V backend fails or refuses; stop at Gate 2 and switch I2V backends instead. Split assets by return on effort:

1. **AI Image-to-Video Flipbooks (3 core loops only)**:
   - `idle`: ~30 frames (`~1.05s` agile pacing or `2.0s` heavy stance), gentle breathing/cloak sway.
   - `combat`: ~16–28 frames (`~0.96s–2.0s`), battle-ready guard stance.
   - `walk`: ~32 frames @ 30 fps (`1.07s`), single full stride cycle.
2. **Motion Cels + Single-Source VFX (Attacks & Utility)**:
   - Default `attack_*`, `camp`, and `investigate` to single static cels paired with subtle Spine bone `20` directional lunge/recoil curves on one-shot attacks. Optionally use **2–3 keyframe cel switches** on 1–2 signature martial attacks when crisp swing/thrust payoff justifies the frames.
   - **Static `defend` Invariant**: Keep `defend` and all `defend_<mode>` clips as **`dur = 0.000s` steady poses (`bones: []`)** — matching 18/18 official DD1 heroes. DD1 loops `defend` (`loop = true`) across the dodge/hit slide while C++ drives the motion; adding bone recoil timelines causes visible mid-dodge loop jitter. Preserve `death` (fade/sink curve) alongside `defend` and `defend_<mode>` inside `defend.skel`.
   - **Single-Source VFX**: Never put the same slash/beam/impact in both `attack_*.skel` (`fx_overlay`) and `.art.darkest` (`.fx`); `.fx` owns target impacts & beams while `fx_overlay` stays performer-attached or is omitted.
   - **Multi-Mode Packing & Zero-New-PNG Aliases**: Pack distinct visual modes into one `<= 3072x2048` `combat.skel` with frame-0 parity and relative `T_SCALE` (`1.0 -> 1.015 -> 1.0`); auxiliary state-machine modes without distinct artwork can alias `combat_<mode>` / `defend_<mode>` inside `combat.skel` & `defend.skel` with **zero new PNGs**.
3. **Resolve (`heroic` / `afflicted`) & UI Badges**: Keep existing 3-layer `.skel`/`.atlas` geometry and **preserve official DD1 vanilla sunburst halo (`heroic`) and iron crown (`afflicted`) regions verbatim by default** — swap only the hero body cutout region (do not AI-regenerate vanilla crowns/halos unless intentionally redesigning them; un-premultiply with `from_pma()` before compositing vanilla resolve layers into showcase media). Supply `24x24` PMA tray badges (`overlays/tray_<trait_id>.png`) for custom `trait_library` afflictions/virtues, and size town event art to `500x240` (keeping event scroll copy concise so it never overflows the parchment).
4. **Zero-Cost `#00FF00` Sheet Batching & Hue Derivation**: Default to an integrated `image-generator` on solid `#00FF00` for `4x2`/`2x2` framed square icons (non-green spans + 3–4px inward inset, no edge keying) and freeform sheets (`2x2` VFX, `5x2` equipment, `3x2` trinkets, 2-panel resolve overlays, 3-pose strips via `key_green_smart` + valley slicing; `--background transparent` via [ai_image.py](./scripts/ai_image.py) is optional fallback). Derive empowered/morphed combat skill icons programmatically in straight alpha from the base high-res icon crop (preserving frame/ink while shifting emissive core hue before `to_pma()`).

## 2. Five-Stage Gate Workflow (Cost & Quality Control)

- **Provider Policy**: Default **all** concepts, masters, static poses, batched sheets, and UI art to an integrated `image-generator` (0 external credits) at **low concurrency (1–2 calls in flight)** with clean single-pass prompts to avoid `HTTP 503` burst capacity failures. Reserve external paid APIs for I2V ([seedance_video.py](./scripts/seedance_video.py) / [seedance_video.ps1](./scripts/seedance_video.ps1) or DashScope/Wan-compatible endpoints via `VIDEO_API_BASE` + `VIDEO_API_KEY`); never assume a video-relay key supports image models — probe `GET /v1/models` via `ai_image.py --check-models` before relying on external image fallback.
- **Gate 0 (Backup & Secrets)**: Copy live `mod/` art to `art_preview/legacy_backup/` first; read API credentials exclusively from environment variables (`IMAGE_API_BASE`, `IMAGE_API_KEY`, `VIDEO_API_BASE`, `VIDEO_API_KEY`) and never hardcode tokens in tracked files.
- **Gate 1 (Concept & Reference Lock)**: Pair upright official DD1 hero crops (locking `~3.8–4.1` head proportions, bold Mignola ink/black shadow cuts, and hollow pitch-black eye sockets) with a **2x2 zoomed-only character feature callout sheet** (hair/collar/armor/weapon/cape crops — never zero refs, and never a tall 7-head full-body splash). Pick 1 of 2–3 concepts, audit dual checklists (identity + DD1 style), and build a composite Master Reference Card + single-frame style ref (`idle_000`, never spritesheets). Leave overall darkening/grime/grain to [dd1_grade.py](./scripts/dd1_grade.py).
- **Gate 2 (`idle` Strict End-to-End Kill-Switch)**: Generate `idle` on `#00FF00` (or `#2040FF` for green outfits), clean/re-pad via `pad_on_chroma()` (`>= 18–20%` margins, even dims), run **1 single-shot I2V proof** (`first_frame` + `last_frame`, `ratio: adaptive`, `480P` for narrow `2:3`/`9:16` silhouettes or `720P` for wide `3:4`/`1:1`/`4:3` poses & thin weapons, disable LLM prompt rewriting where supported) with an explicit **right-facing gaze lock** (zero horizontal head-turn / no `"head poise shift"`), extract/key via [video_to_frames.py](./scripts/video_to_frames.py) (`--despill-mode none` for heroes wearing interior green jade/emerald details, or `gold|crimson|teal` otherwise), pack via [pack_flipbook.py](./scripts/pack_flipbook.py), and verify live preview GIF (zero foot drift, no gaze-wander, clean cutout) **before** drawing `combat`/`walk`/static poses/UI/equipment or spending further video credits.
- **Gate 3 (Full Cast & Scale Audit)**: Generate `combat` + dedicated **mid-stride** `walk` master (no floor shadow), extract one stride cycle via [find_walk_stride.py](./scripts/find_walk_stride.py), generate `3:4`/`4:3` static poses (`>= 12%` margins), inspect contact board, run [audit_world_scales.py](./scripts/audit_world_scales.py) across all animations on one floor line (auditing **both** anatomical skull-to-sole height ~`295–315u` with soles flush at `y_bot = 0.0u` — allowing tall headgear/weapons up to `~355–410u` — **and** horizontal feet/torso alignment around Spine `x = 0` `floor` origin so wide-stride `walk` or leaning poses do not shrink or shift sideways in-game), and clear the Anti-AI-Slop check in [prompt_and_api_playbook.md](./docs/prompt_and_api_playbook.md).
- **Gate 4 (Grade, Pack, Validate & Publish)**:
  1. Benchmark against **unlit** vanilla sprites (`lum < 25` ~50–63%, `p50 <= 10`, `mean` ~27–37, `p90` ~100–120; check `p50` + `dark<64` so soft grey shading isn't missed and already-dark sprites/covers aren't double-crushed).
  2. Run `recommend_dd1_preset()` + [grade_compare_board.py](./scripts/grade_compare_board.py) over a real dungeon backdrop before packing (`apply_dd1_grade()` expects/returns straight alpha — never call `from_pma()` on it; `--emissive-hue` defaults to `"none"`, opt in explicitly to protect glows; measure `mean`/`p50` before applying `cover_dd1` to already-dark covers/headers).
  3. Grade skins independently via [grade_mod_sprites.py](./scripts/grade_mod_sprites.py) (defaults to `--skins A`; won't overwrite `_B/_C/_D` unless `--sync-to-skins` is set), derive real `_B/_C/_D` variants in straight alpha (verify `4/4` distinct SHA-256 hashes), then save everything through `to_pma()`.
  4. Verify `0.0%` PMA overflow via [pma_audit.py](./scripts/pma_audit.py), keep Workshop `mod/` clean (0 `starting_save/`, 0 gallery/temp files, regenerated `modfiles.txt` via [update_modfiles.py](./scripts/update_modfiles.py), preserved `<PublishedFileId>` across script runs), deploy local playtests to `<DARKEST_DUNGEON_DIR>/mods/<Mod>/` without `modfiles.txt`, test live in-game, keep `<ItemDescriptionShort>` `<= 255` and `<ItemDescription>` `< 8,000` UTF-8 bytes (**no inline `[code]` tags** — Steam renders `[code]` as block boxes), store bilingual gallery slides outside `mod/` (`<Mod>_workshop_gallery/`, **every PNG/GIF `< 2 MB`**, dev-only flags stripped from public copy), and publish via `_windows\win32\steam_workshop_upload.exe`.

## 3. DD1 Engine Invariants vs. Pipeline Conventions

**Non-Negotiable DD1 Engine Invariants** (details in [dd1_engine_pitfalls.md](./docs/dd1_engine_pitfalls.md)):
- **Premultiplied Alpha (PMA)**: `GL_ONE, GL_ONE_MINUS_SRC_ALPHA` requires `max(R,G,B) <= Alpha` and `Alpha == 0 => RGB=0` on all RGBA PNGs.
- **Atlas Ceiling**: Flipbook PNGs `<= 3072x2048` (`pack_flipbook.py` auto-fits `packed_h` with `sp_eff = sp_scale * (target_h / packed_h)`).
- **Single-Source VFX & Static `defend` + `death`**: No duplicate `.fx` + `fx_overlay`; keep `defend` & `defend_<mode>` at `dur = 0.000s` (`bones: []`) alongside `death` inside `defend.skel`.
- **Monster `flipX=1` Contracts**: Pack monsters facing **RIGHT**, include `fxchest`..`fxdeath` bones, and supply `16x256` `tint.png` LUTs.
- **Steam Workshop Upload**: Invoke `_windows\win32\steam_workshop_upload.exe` (not outer `_windows\`) piping `echo.`, keep `<ItemDescriptionShort>` `<= 255` and `<ItemDescription>` `< 8,000` UTF-8 bytes (never use `[code]` inline on Steam — it renders as a block box; avoid raw `[...]` inside `[b]`), keep every web-gallery PNG/GIF strictly `< 2 MB` (`< 2,097,152 B`), and keep `starting_save/`, gallery slides, and dev-only flags strictly out of `mod/` and public descriptions.

**Recommended Pipeline Conventions**:
- **Scale & Floor Baseline**: `root=1.065`, `sp_scale=0.645`, `floor=178.5x31.5`, `y_sp = h_sp / 2.0` (`y_bot = 0.0u` flush soles; optional `--y-offset` if a sprite needs slight shadow immersion), anchored by **anatomical skull-to-sole height** (`~295–315u` matching vanilla heroes, letting tall headgear/weapons extend above), validated with `spine21.parse()`.
- **Chroma & GIF Safety**: Pair `#00FF00` with optional `--despill-mode gold|crimson|teal` (`#2040FF` uses `none`) — **warning**: heroes wearing interior green jade/emerald jewelry or trims on `#00FF00` MUST use `--despill-mode none` (never `teal`, which globally zeroes interior pixels where `G > max(R,B) + 18`); always convert GIFs via `.convert("RGB").convert("P", ...)` before saving.

## 4. Detailed References & Helper Scripts

- Engine math, 5+1 grading presets, Spine contracts, monster specs, Workshop upload: [dd1_engine_pitfalls.md](./docs/dd1_engine_pitfalls.md)
- Prompts, master cleaning, I2V stride math, sheet slicing, gallery/attribution: [prompt_and_api_playbook.md](./docs/prompt_and_api_playbook.md)
- Engineering retrospective (Chinese): [retrospective_zh.md](./docs/retrospective_zh.md)
- Scripts (`./scripts/`): [spine21.py](./scripts/spine21.py), [dd1_grade.py](./scripts/dd1_grade.py), [grade_compare_board.py](./scripts/grade_compare_board.py), [grade_mod_sprites.py](./scripts/grade_mod_sprites.py), [audit_world_scales.py](./scripts/audit_world_scales.py), [find_walk_stride.py](./scripts/find_walk_stride.py), [ai_image.py](./scripts/ai_image.py), [seedance_video.py](./scripts/seedance_video.py), [seedance_video.ps1](./scripts/seedance_video.ps1), [video_to_frames.py](./scripts/video_to_frames.py), [pack_flipbook.py](./scripts/pack_flipbook.py), [pma_audit.py](./scripts/pma_audit.py), [update_modfiles.py](./scripts/update_modfiles.py)
