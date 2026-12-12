# Prompting, Reference Locking & API Playbook

Production guidelines for visual consistency, Seedance 2.5 looping, multi-model
fallback, and transparent sprite-sheet batching.

---

## 1. Gate 1 Reference Locking Kit

1. **Concept Selection (Zero Video & Zero External Image Cost)**:
   - Default to an integrated `image-generator` workflow to generate 2-3 cohesive design variations first (reserve external paid APIs strictly for Seedance video generation, using [ai_image.py](../scripts/ai_image.py) only as fallback or for explicit `--background transparent` sheet batching).
   - Pick one direction with unambiguous silhouette and high contrast under dark dungeon lighting.
2. **Authentic DD1 Proportion Blueprint (`~3.8–4.1` Heads Tall)**:
   - Extract an upright official DD1 hero sprite (`from_pma()` + upright rotation, e.g., `highwayman` or `musketeer`) and pass it explicitly as the **body proportion, ink weight, and shadow-value blueprint**.
   - Keep costume references cropped to **zoomed detail callouts only** (never pass a tall 6-head full-body draft alongside a DD1 blueprint or generators will drift tall/slender).
3. **Master Reference Card (Composite PNG)**:
   - Stitch onto one sheet: full-body front/3-4 standing view + zoomed callouts (head/hair/face, weapon hilt/blade, cloak emblem, boots/gauntlet) + flat palette swatches.
   - Pass this Master Reference Card to **every** subsequent pose and equipment prompt.
4. **Single-Frame Art Style Reference**:
   - Extract **one** frame (e.g., `idle_000`) from a target DD1 style hero (vanilla or a clean flipbook benchmark mod) and pass that single image as the style reference.
   - **Never** feed a full multi-frame spritesheet (e.g., a 30-frame atlas) as a reference image — models will try to imitate grid layouts or clone repeated tiny figures.
5. **Design for Low-Res Video & Downscaling**:
   - Flipbooks are generated at `480p` and scaled to `~430px` tall in-game.
   - Use bold DD1 dark ink outlines, clean plane separation, and clear tears/damage shapes; omit hair-thin scratches, tiny jewelry chains, or noisy fabric textures (they shimmer across frames).
6. **Lean Anti-Default Prompting & Frontend/Backend Split**:
   - Do **not** bloat prompts to 250+ words with dense `STRICTLY NO ...` / `MANDATORY ...` rule walls or extreme aging words (`gaunt`, `weathered`, `brutal`): overloading image models dilutes attention (causing dropped accessories or tightened margins) and over-ages faces.
   - Keep prompts lean (`~60–100` words) by strictly splitting responsibilities between the generator and code:

| Responsibility | Keep in Image Prompt (Irreversible) | Strip from Prompt -> Handle in Code (`dd1_grade.py` / `pack_flipbook.py`) |
| :--- | :--- | :--- |
| **Style & Form** | ~3.9-head DD1 proportions, sharp angular dip-pen linework, solid shadow cuts, face structure | Overall brightness targets, black-% coverage rules, midtone/highlight compression |
| **Texture & Color** | Base hue family + bright saturated emissive color (e.g. cyan spirit flame) | Aged parchment/umber tint, dirt/grime, paper grain (especially video frames, where static noise flickers!) |
| **Framing & Rig** | Mid-stride / combat stance, handedness, `>= 12–15%` chroma margin, **no floor shadow** | Ground `floor` shadow, exact 430px height normalization, feet centroid anchoring, A/B/C/D palette tweaks |

---

## 2. Canvas Aspect Ratio, Margins & Weapon-Hand Consistency

1. **Wide Poses Need `3:4` or `4:3` + `>= 12%` Margins & Right Chroma Color**:
   - Narrow `9:16` canvases frequently clip extended rapier/spear tips or flowing capes (e.g., during `walk`, lunges, thrusts, sweeps, or disengages).
   - Pick the chroma backdrop that contrasts best with the hero's palette: solid `#00FF00` **chroma green** (`--key-color green`) when indigo, purple, or cyan spirit flames dominate; solid `#2040FF` **royal blue** (`--key-color blue`) when green/forest hues dominate (never white backdrops for ivory/white outfits).
   - Explicitly prompt for **"entire body, weapon tip, and cloak fully inside frame with at least 12% solid chroma padding on all four sides, no floor shadow"**, and use `3:4` or `4:3` for wide action poses.
2. **Prevent Dominant-Hand Swaps & Shoulder Anatomy Errors on 3/4 Torsos**:
   - When prompting deep lunges, ripostes, or back-step thrusts in 3/4 view, AI generators naturally tend to place the forward thrusting weapon in whichever arm faces the camera.
   - Explicitly anchor handedness and silhouette direction every time (e.g., *"hero faces right; right hand holds the extended weapon forward toward the right edge, left arm pulled back for balance; never switch the weapon into the left hand"*).
   - For **sideways en-garde `combat` stances** with a raised rear balance hand, explicitly orient the torso sideways so the **weapon shoulder leads forward toward the enemy** while the **off-hand shoulder visibly trails behind on the back side**, preventing the raised off-hand from emerging behind the wrong (front) shoulder. Double-check all generated poses on the Gate 3 contact board before video generation.
3. **Gate 2 / Gate 3 Visual Rejection Checklist** (fix before spending further video credits or shipping):
   - **480p Texture Boiling / Shimmer**: Dense hair strands, tiny chains, or micro-patterns flickering across flipbook frames -> simplify the master frame's ink shapes and regenerate.
   - **Airbrushed Plastic Shading / Weak Ink Weight**: Smooth gradients or missing black shadow cuts -> redraw with harder Mignola-style black polygons, and grade with `post_heavy_v2` audited against raw unlit vanilla sprites (`~50–63%` `lum < 25`).
   - **Stiff / Low-Readability Attack Silhouettes**: Poses that look like standing idle instead of wind-up or impact -> redraw with exaggerated silhouette extension and clear `fx_overlay`.
   - **Anatomy / Anchor Defects**: Feet drifting/floating, weapon-hand swaps across 3/4 turns, or rear off-hand emerging from the front shoulder -> reject and regenerate before packing.

---

## 3. Seedance 2.5 Loop Parameters & `walk` Single-Stride Math

### Recommended Video Task Settings (`seedance_video.py` / `seedance_video.ps1`)
Configured via `VIDEO_API_BASE` and `VIDEO_API_KEY`:
- **Model**: `seedance-2.5`
- **Resolution / Duration**: `480p`, `5s`, `watermark: false` (ample detail for `430px` DD1 height at minimal credit cost).
- **Looping**: Pass `--loop-frame` (`-LoopFrame` in PowerShell) so the exact same master image is sent as both `role: "first_frame"` and `role: "last_frame"`.
- **Aspect Ratio**: Keep `--ratio adaptive`. Explicit `"9:16"` can be rejected (`The parameter ratio specified in the request is not valid`) when both `first_frame` and `last_frame` are attached, while omitting/blanking `ratio` can also fail API enum validation.
- **Camera Locking Prompt**: State *"locked static orthographic 2D game sprite camera, zero zoom, zero pan, solid #00FF00 flat chroma green (or #2040FF royal blue) background, no floor shadow, smooth cyclic motion returning smoothly to the exact starting pose"*.

### Walk Master Frame & Treadmill Prompting (Anti-Awkward Walk)
1. **Never generate `walk` from a standing `idle` pose**: AI video models struggle to initiate a natural gait from standing still, producing stiff tiptoes or same-side arm/leg marching. Always draw a dedicated **mid-stride** `walk` master frame first (3/4 facing right, front foot planted forward, rear foot pushing off, arms swinging naturally in opposition, no floor shadow).
2. **Treadmill In-Place Prompt**: Explicitly tell Seedance 2.5 the hero is **"marching forward in place on a treadmill facing right"** under a locked orthographic camera so the hero cycles cleanly in place without drifting off-screen.

### Extracting One Clean Stride Cycle for `walk`
A 5-second AI walk video typically contains **3 to 4 full walk cycles** (~120 frames total). Resampling all 5 seconds down into a 1.07-second 32-frame DD1 `walk` flipbook produces an unnaturally frantic speed-walk.

Instead, isolate **one complete same-foot stride cycle** via [find_walk_stride.py](../scripts/find_walk_stride.py) before sampling frames:
1. Extract all raw frames (`frames_all/f_%04d.png`).
2. `find_walk_stride.py` crops the lower body region (bottom `45%` of frame height) in luminance and computes the L1 mean difference relative to frame `0` (`f_0001.png`) across frame indices `t = 1..N`.
3. Inspect the L1 curve:
   - The **first local minimum** around mid-stride is typically the **opposite-foot swap** (half cycle) — skip it.
   - The **next strong local minimum** (after one full left+right step) marks one full same-foot stride return.
4. Pass `--start-frame` and `--end-frame` to [video_to_frames.py](../scripts/video_to_frames.py) (`--frames 32 --fps 30`) so it uniformly resamples only that single cycle, producing a smooth `1.07s` walk loop.

---

## 4. Multi-Model Fallback & Transparent Sheet Batching

1. **Image Provider Routing**:
   - Default to an integrated image-generator workflow when available for concepts, master frames, static combat/utility poses, and UI/keyart images so external paid API credits are saved for video tasks.
   - Fall back to an OpenAI-compatible image endpoint via [ai_image.py](../scripts/ai_image.py) (`IMAGE_API_BASE` + `IMAGE_API_KEY`) when an integrated generator is unavailable/blocked (`HTTP 400`/`429`), fails a pose requirement after retries, or when `--background transparent` sheet batching is explicitly needed. Always keep the exact same Master Reference Card attached via `--ref`.
2. **Batch Small Transparent Assets onto Grids (`--background transparent`)**:
   - Instead of paying per icon/FX call, generate grouped assets on true transparent PNG sheets (`--background transparent`):
     - Combat VFX: `2x2` quadrant sheet (4 distinct effects well separated inside quadrants).
     - Equipment upgrade tiers (Lv0-Lv4): 5-column horizontal strip for weapons, 5-column strip for armours (10 icons in 2 calls).
     - Resolve overlays: 2-panel sheet (Heroic crown + Afflicted shadow wreath).
   - Slice horizontally using alpha column density `(a > 24).sum(axis=0)`: search for the minimum alpha valley within `±6%` around each expected divider `W * k / n_cols`, then trim padding and `fit_center` onto target icon dimensions (e.g., `72x144` equipment slots).
3. **Stripping Baked Checkerboards from `--background opaque`**:
   - When using `/v1/images/edits` with `--background opaque`, image models sometimes hallucinate a grey-and-white checkerboard behind the subject.
   - Always inspect opaque edits visually. If a checkerboard appears, flood-fill from all four borders where `sat <= 22` and `lum >= 118`, dilate slightly for fringe cleanup, convert to RGBA, and composite cleanly over a dark dungeon background gradient (e.g., for `guild_header` or promo cards).

---

## 5. Workshop Packaging & AI Co-Creation Attribution

- **Internal QA vs. Public Workshop Gallery**: Use side-by-side comparisons against **raw unlit** official DD1 heroes during Gate 1/2 QA, but render public Workshop gallery GIFs (`art_preview/workshop_gallery/`) as **clean solo centered** hero animations on dark `(24, 22, 26)` backgrounds (alongside a dual-mode combat GIF if applicable, plus poses/VFX/equipment/bilingual skill-overview infographic cards and graded 512/keyart covers). Always refresh gallery media after any post-grading pass (`post_heavy_v2` / `cover_dd1`).
- **Upload Boundary & Byte Budget**: `steam_workshop_upload.exe` uploads mod assets, `preview_icon.png`, and `project.xml` description/change notes only (and overwrites `modfiles.txt` + `project.xml` on upload); top carousel gallery images/GIFs are uploaded on the Steam Workshop web page. Keep `<ItemDescription>` safely under **8,000 UTF-8 bytes** (Chinese = 3 bytes/char; offload dense skill stats to gallery skill-overview cards and export unescaped `workshop_description_bbcode.txt` for web edits).
- In `mod/project.xml`, include a clear, honest upfront AI-assisted WIP disclosure & co-creation attribution banner crediting the author alongside the AI tools/models actually used in that project.
