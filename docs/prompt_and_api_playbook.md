# Prompting, Reference Locking & API Playbook

Production guidelines for visual consistency, image-to-video looping (Seedance-compatible and DashScope/Wan-compatible endpoints via `VIDEO_API_BASE` + `VIDEO_API_KEY`), multi-model fallback, chroma-screen sprite-sheet batching, and bilingual Workshop galleries.

---

## 1. Gate 1 Reference Locking Kit

1. **Concept Selection (Zero Video & Zero External Image Cost)**:
   - Default to an integrated `image-generator` workflow to generate 2-3 cohesive design variations first (reserve external paid APIs strictly for I2V video generation, using [ai_image.py](../scripts/ai_image.py) only as fallback if `--check-models` confirms image support).
   - Pick one direction with unambiguous silhouette and high contrast under dark dungeon lighting.
2. **Authentic DD1 Proportion Blueprint (`~3.8–4.1` Heads Tall) + Zoomed-Only Character Callouts**:
   - Extract upright official DD1 hero sprites (`from_pma()` + upright rotation, e.g., `highwayman` or `musketeer`) and pass them explicitly as the **body proportion, ink weight, hollow pitch-black eye socket, and shadow-value blueprint**.
   - **Avoid both extremes**: generating a known character with *zero* visual character references drops iconic hair/silhouette traits into a generic OC, whereas passing a tall 6–7 head full-body splash/turnaround alongside DD1 refs pulls proportions tall (`4.5–5.3h`) and reintroduces modern shading/visible anime eyes.
   - **Proven Winning Pattern**: Build a **2x2 Zoomed Feature Callout Sheet** containing cropped details ONLY (hair/streaks, collar/pauldrons/bodice, weapon/arm, cape/boots — zero full-body tall figures), pair it with upright DD1 vanilla sprites, and explicitly override eyes in the prompt to **DD1 pitch-black hollow shadowed eye sockets** (auditing both character fidelity and DD1 style before Gate 2). When adapting an existing 3D game character, clean orthographic/model turnaround screenshots can supplement the 2x2 callout sheet for expression and stance cues as long as DD1 `~3.8–4.1` head proportions and hollow dark eyes strictly override tall 3D body proportions.
3. **Master Reference Card (Composite PNG)**:
   - Stitch onto one sheet: full-body front/3-4 standing view + zoomed callouts (head/hair/face, weapon hilt/blade, cloak emblem, boots/gauntlet) + flat palette swatches.
   - Pass this Master Reference Card to **every** subsequent pose and equipment prompt.
4. **Single-Frame Art Style Reference**:
   - Extract **one** frame (e.g., `idle_000`) from a target DD1 style hero (vanilla or community Workshop benchmark) and pass that single image as the style reference.
   - **Never** feed a full multi-frame spritesheet (e.g., a 30-frame atlas) as a reference image — models will try to imitate grid layouts or clone repeated tiny figures.
5. **Design for Low-Res Video & Downscaling**:
   - Flipbooks are generated at `480P–720P` and downscaled to DD1 sprite height (typically `~420–460px` source before Spine scaling).
   - Use bold DD1 dark ink outlines, clean plane separation, and clear tears/damage shapes; omit hair-thin scratches, tiny jewelry chains, or noisy fabric textures (they shimmer across frames).
6. **Lean Anti-Default Prompting & Frontend/Backend Split**:
   - Do **not** bloat prompts to 250+ words with dense `STRICTLY NO ...` / `MANDATORY ...` rule walls or extreme aging words (`gaunt`, `weathered`, `brutal`): overloading image models dilutes attention (causing dropped accessories or tightened margins) and over-ages faces.
   - Keep prompts lean (`~60–100` words) by strictly splitting responsibilities between the generator and code:

| Responsibility | Keep in Image Prompt (Irreversible) | Strip from Prompt -> Handle in Code (`dd1_grade.py` / `pack_flipbook.py`) |
| :--- | :--- | :--- |
| **Style & Form** | ~3.9-head DD1 proportions, sharp angular dip-pen linework, solid shadow cuts, face structure | Overall brightness targets, black-% coverage rules, midtone/highlight compression |
| **Texture & Color** | Base hue family + bright saturated emissive color (e.g. cyan spirit flame) | Aged parchment/umber tint, dirt/grime, paper grain (especially video frames, where static noise flickers!) |
| **Framing & Rig** | Mid-stride / combat stance, handedness, `>= 12–15%` chroma margin, **no floor shadow** | Ground `floor` shadow, anatomical height normalization, feet centroid anchoring, A/B/C/D palette tweaks |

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
3. **Gate 2 / Gate 3 Anti-AI-Slop Visual Rejection Checklist** (fix before spending further video credits or shipping):
   - **480p Texture Boiling / Shimmer**: Dense hair strands, tiny chains, or micro-patterns flickering across flipbook frames -> simplify the master frame's ink shapes and regenerate.
   - **Airbrushed Plastic Shading / Weak Ink Weight**: Smooth gradients or missing black shadow cuts -> redraw with harder Mignola-style black polygons, measure raw luminance (`measure_luminance_stats`), and run [grade_compare_board.py](../scripts/grade_compare_board.py) against raw unlit vanilla sprites (`~50–63%` `lum < 25`, `p50 <= 10`, `~27–37` mean luminance) to pick the right preset per character without over-crushing dark palettes.
   - **Stiff / Low-Readability Attack Silhouettes**: Poses that look like standing idle instead of wind-up or impact -> redraw with exaggerated silhouette extension and clean single-source VFX.
   - **Anatomy / Anchor / Hand Defects**: Feet drifting/floating, weapon-hand swaps across 3/4 turns, rear off-hand emerging from the front shoulder, or extra/fused fingers and broken weapon grips -> reject and regenerate before spending Gate 2 I2V credits or packing.
   - **Horizontal Head-Turn / Gaze Wander**: Hero turning their head toward the camera or left mid-`idle`/`combat` loop instead of watching right-side enemies -> delete `"head poise shift"` / `"head movement"` from the I2V prompt, add an explicit right-facing gaze lock, and shorten `idle`/`combat` duration to `3s` on flexible-duration models.

---

## 3. I2V Loop Parameters & `walk` Single-Stride Math

### Pre-Video Master Cleaning (`pad_on_chroma`) & Keying Hygiene
Before spending I2V credits on a newly generated master pose:
1. Chroma-key the raw master (`key_green_smart` / `key_blue_smart` + `--despill-mode`) and visually verify the cutout has zero stray artifacts, missing limbs, or background gradients. On `#00FF00` green screens, `--despill-mode teal` safely protects cool slate-teal/sapphire hues (`B >= G - 4`) and tarnished antique gold (`R > G`), **but NEVER use `--despill-mode teal` on heroes wearing interior green jade/emerald gems or trims** — `despill_teal_safe()` globally zeroes alpha wherever `G > max(R, B) + 18` and will punch transparent holes through green gemstones; use `--despill-mode none` instead. Authentic DD1 hollow pitch-black eyes also eliminate interior green-screen eye holes.
2. Pass the clean RGBA cutout through `pad_on_chroma()` in [video_to_frames.py](../scripts/video_to_frames.py): it trims to opaque bounds, binarizes outermost anti-aliased fringe (`alpha >= 96 -> 255`), and re-composites onto mathematically uniform `#00FF00` or `#2040FF` with `>= 18–20%` padding on all 4 sides and even pixel dimensions (`>= 1200px` long side). Never feed uneven AI-painted green screens directly to I2V models.
3. **Aspect-Aware Resolution Split (`480P` vs `720P`)**:
   - **`480P`**: Cost-optimal for narrow vertical `2:3`/`9:16` silhouettes and cheap Gate 2 motion drafts.
   - **`720P`**: Recommended for wide `3:4`, `1:1`, and `4:3` poses (long polearms/staves/brushes, `combat` & `walk` stances, bosses, thin blades/ribbons). On `1:1` or `4:3`, `480P` forces blurry `>1.0x` upscaling and rougher H.264 4:2:0 edges, whereas `720P` preserves supersampled downscale headroom. On flexible-duration I2V backends, combining **`720P` + `duration: 3s`** on `idle`/`combat` delivers crisp edges while cutting mid-clip idle acting.

### Recommended I2V Task Settings (`VIDEO_API_BASE` + `VIDEO_API_KEY`)
- **Looping**: Pass `--loop-frame` (`-LoopFrame` in PowerShell) so the exact same cleaned master image is sent as both `first_frame` and `last_frame`.
- **Aspect Ratio**: Keep `--ratio adaptive`. Explicit `"9:16"` can be rejected when both `first_frame` and `last_frame` are attached, while omitting/blanking `ratio` can also fail API enum validation.
- **Prompt Rewriting**: When using backends with an automatic prompt-expansion toggle (e.g., DashScope/Wan `prompt_extend`), set **`prompt_extend: false`** so LLM rewriting never injects camera pans, zooms, or lighting changes.
- **Strict Gate 2 Kill-Switch**: Never draw `combat`, `walk`, static poses, UI, or equipment — and never fall back to pure Spine bone rigs for core loops — until **1 single-shot `idle` I2V proof** clears generation, chroma keying, foot-drift/gaze-lock inspection, and live preview GIF review.
- **Camera Lock**: Always specify *"locked static orthographic 2D game sprite camera, zero zoom, zero pan, completely uniform solid flat #00FF00 chroma green (or #2040FF royal blue) background, no floor shadow, smooth seamless cyclic motion returning to the exact starting pose"*.
- **Gaze Lock**: **Never** write `"head poise shift"`, `"head movement"`, or `"looking around"` in `idle`/`combat` I2V prompts — video models interpret head movement as horizontal yaw rotation toward the camera/left. Always state explicitly: *"head angle and gaze strictly locked facing 3/4 right toward right-side enemies at all times; NEVER turn head left or toward the camera; head only bobs subtly vertically (1–3px) with breathing."*
- **Duration Tuning**: Use `3s` for `idle`/`combat` on flexible-duration backends (72 native frames @ 24fps is ample for 24–30 flipbook frames and suppresses mid-clip acting) and `5s` for `walk` so `find_walk_stride.py` has multiple full stride cycles to isolate one clean same-foot stride. (On fixed-5s backends like `seedance-2.5` via [seedance_video.py](../scripts/seedance_video.py), keep `--duration 5 --ratio adaptive --resolution 480p --loop-frame`.)

### Walk Master Frame & Treadmill Prompting (Anti-Awkward Walk)
1. **Never generate `walk` from a standing `idle` pose**: AI video models struggle to initiate a natural gait from standing still, producing stiff tiptoes or same-side arm/leg marching. Always draw a dedicated **mid-stride** `walk` master frame first (3/4 facing right, front foot planted forward, rear foot pushing off, arms swinging naturally in opposition, no floor shadow).
2. **Treadmill In-Place Prompt**: Explicitly tell the I2V model the hero is **"marching forward in place on a treadmill facing right"** under a locked orthographic camera so the hero cycles cleanly in place without drifting off-screen.

### Extracting One Clean Stride Cycle for `walk`
A 5-second AI walk video typically contains **3 to 4 full walk cycles** (~120 frames total). Resampling all 5 seconds down into a 1.07-second 32-frame DD1 `walk` flipbook produces an unnaturally frantic speed-walk.

Instead, isolate **one complete same-foot stride cycle** via [find_walk_stride.py](../scripts/find_walk_stride.py) (auto-scales frame windows to video length/FPS and alpha-weights RGBA inputs if already keyed) before sampling frames:
1. Extract all raw frames (`frames_all/f_%04d.png`).
2. `find_walk_stride.py` crops the lower body region (bottom `45%` of frame height) in luminance and computes the L1 mean difference relative to frame `0` (`f_0001.png`) across frame indices `t = 1..N`.
3. Inspect the L1 curve:
   - The **first local valley** around mid-stride is typically the **opposite-foot swap** (half cycle) — skip it.
   - The **next strong local valley** (after one full left+right step) marks one full same-foot stride return.
4. Pass `--start-frame` and `--end-frame` to [video_to_frames.py](../scripts/video_to_frames.py) (`--frames 32 --fps 30`) so it uniformly resamples only that single cycle, producing a smooth `1.07s` walk loop.

---

## 4. Multi-Model Fallback & Zero-Cost Sheet Batching

1. **Image Provider Routing & Concurrency Control (Built-In Default)**:
   - Default to an integrated `image-generator` workflow for concepts, master frames, static combat/utility poses, batched sheets, and UI/keyart images so external paid API credits are saved exclusively for I2V video tasks.
   - **Low Concurrency Guard**: Run built-in image generation at **low concurrency (1–2 calls in flight)** with clean single-pass prompts to avoid `HTTP 503` burst capacity failures.
   - **Verify Image Model Support Before Fallback**: Many API key groups on third-party video relays are video-only. Before relying on [ai_image.py](../scripts/ai_image.py) (`IMAGE_API_BASE` + `IMAGE_API_KEY`) as a fallback (e.g., if integrated image generation is unavailable or `--background transparent` sheet batching is explicitly needed), run `python scripts/ai_image.py --check-models` (`GET /v1/models`) to verify an image model is actually enabled on the active key. Always keep the exact same Master Reference Card attached via `--ref`.
2. **Zero-Cost `#00FF00` Chroma-Screen Sheet Batching (Primary Workflow)**:
   - Generate multi-item sheets on flat solid `#00FF00` chroma green (or `#2040FF` royal blue) (`0` external credits): `4x2` skill icons + `portrait_roster`, `2x2` camp icons, `2x2` VFX bursts, `5x2` weapons & armours (`Lv0–Lv4`), `3x2` trinkets, `2`-panel resolve overlays, and `3`-column horizontal static pose strips.
   - **Framed square icons** (`skill_icons`, `camp_icons`, `portrait_roster`): locate grid cells via non-green span detection (`~((G > 165) & (R < 95) & (B < 95))`) and crop with a **3–4px inward border inset** into the dark icon frame — **never** run chroma-key matte extraction on framed square icons, or green anti-aliasing will bleed into the dark border.
   - **Freeform items, VFX & pose strips**: key with `key_green_smart` + palette-safe `--despill-mode` (`gold|crimson|teal`), slice horizontally/vertically via alpha-density spans or minimum-alpha valleys within `±6%` around `W * k / n_cols`, trim alpha, and either `fit_center` onto target icon slots (`72x144` equipment/trinkets) or scale pose strips uniformly by median height (verified in the Unified World-Scale Audit).
   - **External Transparent Fallback (`--background transparent`)**: When calling `ai_image.py --background transparent`, slice directly by alpha-density valleys without keying.
3. **Stripping Baked Checkerboards from `--background opaque`**:
   - When using `/v1/images/edits` with `--background opaque`, image models sometimes hallucinate a grey-and-white checkerboard behind the subject.
   - Always inspect opaque edits visually. If a checkerboard appears, flood-fill from all four borders where `sat <= 22` and `lum >= 118`, dilate slightly for fringe cleanup, convert to RGBA, and composite cleanly over a dark dungeon background gradient (e.g., for `guild_header` or promo cards).

---

## 5. Workshop Packaging, Bilingual Photo Gallery & Attribution

- **Internal QA vs. Public Workshop Gallery**: Use side-by-side comparisons against **raw unlit** official DD1 heroes during Gate 1/2 QA, and verify per-character adaptive grading presets over a real dungeon backdrop before locking `mod/` sprites. Store public Workshop gallery slides and GIFs strictly **outside `mod/`** (e.g., `<Mod>_workshop_gallery/`) so they never bloat the uploaded `.mod` payload. Always refresh gallery media after any post-grading or mechanics pass.
- **Bilingual Gallery Craft (`1920x1080` Infographic Slides)**:
  - Composite real finished mod assets (icons, DD1 hero `[4 3 2 1]` / enemy `[1 2 3 4]` rank dots, combat/Resolve art, 4-skin lineups, rarity-framed trinkets, Lv 0–4 equipment) onto dark gothic cards via a reproducible Python builder (`0` external credits).
  - **Zero Font Tofu (`□`)**: Never assume Windows CJK/Latin fonts include all Unicode arrows/symbols (`↔`, `→`, `✦`). Verify glyph support or draw crisp vector arrows directly with Pillow lines/polygons rather than relying on font glyphs.
  - **GIF Pacing & 2 MB Upload Budget**: Split distinct core loops (`idle`, `walk`, each `combat` stance) into separate GIFs at natural playback speed (`~65–100 ms/frame`) rather than flashing rapid mashups; on multi-beat attack or Resolve showcase GIFs, hold key impact frames and vanilla Resolve backdrops (`~600–1200 ms`) so viewers can read them. Keep every gallery PNG/GIF strictly `< 2 MB` (`2,097,152 B`; export dense `1920x1080` slides as 4:4:4 JPEG `quality=95, subsampling=0, optimize=True` when PNG nears 2 MB), and scrub dev-only flags (e.g., `--with-test-save`) from slide text before publishing.
  - **CJK Kinsoku Wrapping & Visual Inspection**: Prevent orphan leading punctuation (`。，、！？：；）」】`) when wrapping Chinese lines, and visually inspect **every** rendered slide PNG before publishing to catch clipped portraits, overlapping text, or stale stat numbers.
- **Upload Boundary & Byte Budget**: `steam_workshop_upload.exe` uploads mod assets, `preview_icon.png` (`< 1 MB`), and `project.xml` description/change notes only (it overwrites `modfiles.txt`, saves `<PublishedFileId>` back to `project.xml`, and compiles `<PublishedFileId>_<lang>.loc2`); attach gallery slides/GIFs separately on the Steam Workshop web page (`Add/Edit Images & Videos`). Keep `<ItemDescriptionShort>` `<= 255` UTF-8 bytes and `<ItemDescription>` safely under **8,000 UTF-8 bytes** (Chinese = 3 bytes/char; offload dense skill tables to gallery slides and export unescaped `workshop_description_bbcode.txt` for web edits).
- In `mod/project.xml`, include a clear, honest upfront AI-assisted WIP disclosure & co-creation attribution banner crediting the author alongside the AI tools/models actually used in that project.
