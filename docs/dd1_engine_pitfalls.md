# Darkest Dungeon 1 Engine Pitfalls & Packing Contracts

Detailed mathematical, Spine binary, chroma-key, manifest, and Steam Workshop
deployment constraints for Darkest Dungeon 1 class mods.

---

## 1. Premultiplied Alpha (PMA) Math & Audit

### Why Straight Alpha Causes White Halos In-Game
Darkest Dungeon 1's Spine renderer and UI shaders blend RGBA textures using **Premultiplied Alpha**:

```text
GL_ONE, GL_ONE_MINUS_SRC_ALPHA
out_rgb = src_rgb + (1 - src_a) * dst_rgb
```

If a PNG stores **straight alpha** (`src_rgb` not multiplied by `src_a`), semi-transparent edge pixels around dark ink outlines contribute full un-attenuated RGB luminance (`src_rgb` instead of `src_rgb * src_a`), producing bright/white halos against dark dungeon backgrounds.

### Strict `to_pma()` / `from_pma()` Contract
1. **Un-premultiply extracted vanilla/Workshop assets before compositing**: Existing DD1 and Workshop spritesheets (such as `floor` ground shadows) are already PMA. Always call `from_pma()` immediately after cropping them; otherwise compositing and converting back with `to_pma()` double-premultiplies their shadows.
2. **Composite entirely in straight alpha** (`Image.alpha_composite`).
3. **Apply `to_pma()` strictly as the final step before `.save()`**:
   - `rgb = floor(rgb_straight * (alpha / 255.0) + 0.5)`
   - Enforce `rgb = minimum(rgb, alpha)` per channel everywhere so integer rounding never leaves `R, G, or B > Alpha`.
   - Enforce `rgb[alpha == 0] = 0` so fully transparent pixels leak zero color.

### `pma_audit.py` Pass Criteria
Run [pma_audit.py](../scripts/pma_audit.py) against `mod/` before packaging or testing:
- `RGB > Alpha` overflow pixels: strictly **`0` (`0.0%`)** across every live RGBA PNG.
- Zero-alpha non-zero RGB leaks (`alpha == 0` with `R|G|B > 0`): strictly **`0`**.
- Pure `RGB` (opaque JPEG/PNG covers without an alpha channel, e.g., Workshop preview or `guild_header` if opaque) do not trigger PMA failures; all `RGBA` PNGs must pass 100%.

---

## 2. Dual Chroma Key & Despill (`key_green_smart` / `key_blue_smart`)

Choose the chroma screen that stays farthest from the hero's costume and VFX palette (avoid white/cream backdrops for ivory or white attire), then extract with [video_to_frames.py](../scripts/video_to_frames.py) (`--key-color green` or `--key-color blue`):
- **Use `#00FF00` chroma green (`key_green_smart`)** when the hero wears indigo, purple, or features cyan/sapphire spirit flames (keeps blues/purples 100% opaque while despill clamps excess green to `min(G, max(R, B))`).
- **Use `#2040FF` royal blue (`key_blue_smart`)** when green/forest hues dominate the outfit:

1. **Sample screen color automatically**: Compute `bg` as the median RGB across the four `20x20` corner patches of frame 0.
2. **Border flood-fill + distance matte**: Compute blue dominance `dom = B - max(R, G)` relative to `bg_dom`, flood-fill from image edges, and dilate edge mask by `MaxFilter(5)`.
3. **Distinguish H.264 interior compression holes from sky-blue costume details**:
   - Compressed video often leaves enclosed dark/royal-blue spots inside cape tears or under-arm gaps.
   - Royal-blue screen holes satisfy `((b - g) > 95.0) & ((g - r) < 30.0) & (dist < 110.0)`.
   - Sky/cyan-blue costume details (gems, glowing trims) have elevated green relative to red (`(g - r) >= 30.0`), keeping them opaque while punching interior holes cleanly.
4. **True background color unmixing + channel despill + fringe attenuation**:
   - Unmix: `fg = minimum(clip((rgb - (1 - a) * bg) / max(a, 0.12), 0, 255), rgb)` — always cap unmixing by observed `rgb` so H.264 ringing never divides up into bright white/magenta halos.
   - Despill: clamp the keyed channel (`B` for blue screen, `G` for green screen) to `max` of the other two channels.
   - Gently attenuate low-alpha outer pixels (`alpha < 0.75–0.80`) and pull H.264 4:2:0 pale-grey/magenta ringing (`defringe_video_ink_halo`) along dark `#000000` ink perimeters back into crisp black ink while guarding high-saturation outer VFX sparks.
5. **H.264 4:2:0 Ringing & Premultiplied-Alpha Frame Resizing**:
   - 480p/720p H.264 4:2:0 I2V video subsampling bleeds washed-out green/grey ringing (`[75..95, 130..185, 65..95]`) around `#000000` ink borders; tighten green-dominance ramps (`0.36..0.10`) and never upscale straight-alpha video frames with `Image.LANCZOS` or `Image.BICUBIC` (both have negative filter lobes that ring bright interior colors across thin dark outlines into low-alpha borders). Always resize in PMA space via strictly non-negative `from_pma(to_pma(im).resize(..., Image.BILINEAR))`.
6. **Palette-Safe Despill Modes (`--despill-mode gold|crimson|teal`, `--key-color green` only)**:
   - Generic green despill (`G = min(G, max(R, B))`) damages warm metallic gold (`R > G`), strips cool blue-teal tones (`B >= G - 4`), or leaves olive-green fringes on crimson VFX/embers. `--despill-mode` in [video_to_frames.py](../scripts/video_to_frames.py) applies exclusively to `--key-color green` (combining it with `--key-color blue` exits with an error):
     - `gold` (`despill_gold_safe`): strips genuine neon green spill (`excess_g > 6` or `semi & (g > b + 16) & (g > r * 0.86)`) while keeping antique/metallic gold (`R > G`) intact.
     - `crimson` (`despill_crimson_vfx`): removes olive-green perimeter bleed on red/amber embers and clamps residual green inside glowing red cores (`g = min(g, max(b * 0.9, r * 0.50))`).
     - `teal` (`despill_teal_safe` + `key_green_smart` pre-clamp guard): protects cool blue-teal regions (`(b >= g - 4.0) & (r < 195.0)`) inside `key_green_smart` **before** channel clamping so cool edges aren't desaturated prior to despill.

### Pillow RGBA→P GIF Palette Corruption Pitfall & Grading Preset Split
- **Pillow GIF bug**: Calling `im.convert("P", palette=Image.ADAPTIVE)` directly on an `"RGBA"` image can corrupt adaptive palette entries (turning sprites bright red on opaque backgrounds). Always convert `.convert("RGB").convert("P", palette=Image.ADAPTIVE, ...)` before saving GIFs.
- **Bimodal Luminance Diagnostics (`p50` & `dark<64`)**: `mean` luminance alone can mislead — painterly/airbrushed renders can hit `mean ~37` while piling pixels into soft mid-grey shading (`p50 ~22–24`, `dark<64 ~80%`), whereas authentic DD1 comic ink is strongly bimodal (`p50 <= 10`, `dark<25 ~58–63%`, crisp lit planes `p90 ~100–120`). For high-contrast heroes (bright ivory armor paired with dark crimson cloaks or navy legs), compare presets side-by-side over a real dungeon backdrop via [grade_compare_board.py](../scripts/grade_compare_board.py) so bright armor compresses without crushing dark fabrics into flat black.
- **Straight-Alpha Grading & Opt-In Emissive Protection**: `apply_dd1_grade()` expects and returns **straight-alpha RGBA** — never call `from_pma()` on its output (double un-premultiplying blows out semi-transparent edge pixels). `emissive_hue` defaults to `"none"` across all scripts; explicitly pass `--emissive-hue <cool_cyan|warm_gold|crimson|fel_green|auto>` when protecting glowing VFX.
- **Dark-Palette Double-Crush Pitfall**: Bright AI hero renders (`raw mean > 58`) need `post_heavy_v2` to hit vanilla DD1 ink density. However, applying `balanced`/`post_heavy_v2` to naturally dark monsters or dark-clad bosses (`raw mean ~31–41`, `p50 <= 14`) — or applying `cover_dd1` blindly to already-dark nocturnal covers/guild headers (`raw mean < 38`) — double-crushes them down to `mean ~12–22`, destroying silhouette readability against dark ruins. Always measure `mean`/`p50` first and pick a lighter preset (or skip extra crushing) when raw art is already in DD1's dark range.
- **5 Primary Presets + Scene Cover + Custom Tuning (`dd1_grade.py`)**: Measure raw luminance with `measure_luminance_stats(im)` / `recommend_dd1_preset(im)` (bimodal-aware), then verify visually on [grade_compare_board.py](../scripts/grade_compare_board.py) (always skip `floor`, `fx_overlay`, standalone `fx/`, and `72x72` UI icons):
  - `dark_lift` (`shadow_thresh=22, shadow_power=1.45, mid_gamma=0.88, hi_cap=226, anim_grain=0.05`): Gently lifts charcoal/teal detail on very dark silhouettes (`mean <= 26, p50 <= 12`).
  - `dark_preserve` (`shadow_thresh=26, shadow_power=1.55, mid_gamma=1.00, hi_cap=220, anim_grain=0.05`): Preserves native dark fur/hair/cloth (`lum 25–63`) while deepening true shadows (`mean <= 36, p50 <= 14`).
  - `subtle` (`shadow_thresh=42, shadow_power=2.00, mid_gamma=1.07, hi_cap=212, anim_grain=0.06`): Light ink deepening + highlight cap for dark-gothic attire (`mean 36–48`).
  - `balanced` (`shadow_thresh=64, shadow_power=2.60, mid_gamma=1.18, hi_cap=196, anim_grain=0.07`): Moderate push toward DD1 values (`mean 48–60`).
  - `post_heavy_v2` (`shadow_thresh=74, shadow_power=2.90, mid_gamma=1.34, hi_cap=164, anim_grain=0.08`): Strong crush/desaturate for bright AI hero masters (`mean > 60`).
  - `cover_dd1` (`shadow_thresh=54, shadow_power=2.35, mid_gamma=1.34, hi_cap=158`): Dedicated for full-scene covers, `preview_icon.png`, `<hero>_guild_header.png`, and dungeon backdrops.
  - *Fine-Step Intermediates & Kwargs*: `subtle_dark` (`47, 2.15, 1.10, 208`) and `medium_dark` (`52, 2.30, 1.13, 204`) remain built in for dark-and-gold/mid-grey palettes; `apply_dd1_grade()` also accepts optional override kwargs (`shadow_thresh`, `shadow_power`, `mid_gamma`, `hi_cap`, `warm_grime`).

---

## 3. Spine 2.1.27 Scale, Anchoring & Atlas Limits

### Atlas Dimension Ceiling & Packed-vs-World Decoupling
- Keep packed flipbook spritesheet dimensions strictly **`<= 3072 x 2048`**.
- **Packed Pixel Height vs. World Height Decoupling**: For wide poses (`combat`, lunges) or large units, [pack_flipbook.py](../scripts/pack_flipbook.py) steps down `packed_h` automatically until the sheet fits `<= 3072 x 2048` (pass `--no-auto-fit` to disable) and compensates via `sp_eff = sp_scale * (desired_h / packed_h)` inside `.skel` attachments so in-game Spine world height stays invariant (`world_h = target_h * sp_scale`) without silent shrinking.

### Recommended Scale Baseline, Anatomical Height Anchoring & Floor Grounding
The pipeline standardizes on this baseline (inherited from community conventions; any `root.sx * sp_scale * h` matching vanilla anatomical proportions works cleanly):
- Recommended `.skel` `root` bone scale: **`1.065`**
- Recommended attachment Spine scale factor (`--sp-scale`): **`0.645`**
- Horizontal & floor anchoring: compute `feet_band_cx` (mean X of opaque pixels in the bottom 12% of the hero bounding box) for every frame; anchor vertical `y1` to median feet Y, clamp large horizontal drift (`> 6px`) unless `--no-x-clamp` is set (mandatory for wide asymmetrical lunges AND for tailed, caped, or quadruped bosses whose sweeping tails/cloaks enter the bottom 12% band and otherwise trick `feet_band_cx` into injecting artificial sideways jolts), and place frame 0 soles cleanly on the Spine floor line (`y_bot = 0.0u`) via:
  - `x_sp = (cell_w / 2.0 - feet_cx_in_cell) * sp_scale`
  - `y_sp = (h_sp / 2.0) + y_offset` (default `y_offset = 0.0`; avoid unconditionally hardcoding `-4.0`, which drops boots `-4.3u` below the party floor line when `root.sy = 1.065` — pass `--y-offset` only when a specific sprite needs slight shadow immersion).
- Ground shadow (`floor`): `178.5 x 31.5` Spine units centered at `(0.0, 0.0)` in slot `0`.
- **Anatomical Height vs. Total BBox (`idle` & All Poses) & Cross-Animation Horizontal Alignment**: Never normalize `idle` *total bounding box* blindly to `~300–315u` when a hero wears tall crowns, collars, halos, plumes, or carries tall vertical staves/polearms — doing so shrinks the human head and torso by ~12–20% relative to vanilla DD1 heroes (`~295–315u` anatomical skull-to-sole height on Highwayman/Crusader/Occultist). Anchor `idle` by **anatomical skull-to-sole height** (allowing headgear/weapons above the skull to bring total bbox to `~355–410u`), match every other pose's head/torso proportions to `idle` (never forcing crouching `camp`/`investigate` or raised-weapon poses to a fixed `430px` bbox), and audit all animations side-by-side against vanilla heroes on one shared floor line via [audit_world_scales.py](../scripts/audit_world_scales.py). Because wide-stride `walk` frames and leaning `idle`/`combat` poses normalized independently by `union_h` + `feet_band_cx` can differ in perceived stature or drift horizontally in-game, check both `y_bot` AND `x_ft` relative to Spine `x = 0` (`floor` origin) across every loop.
- Always verify every generated `.skel` with a `spine21.parse(open(skel_path, "rb").read())` round-trip check.

---

## 4. Static Cels, `defend`/`death` & Three-Layer Resolve Contracts

1. **Attack Poses, `camp`, and `investigate`**:
   - Inherit the hero's existing DD1 `.skel` bone `20` lunge/recoil curves rather than generating fragile bone rigs. Default to single static cels (with `.art.darkest` `.fx` owning target/slash effects — see item 5), while optionally using **2–3 keyframe cel switches** on 1–2 signature martial attacks when crisp swing/thrust payoff justifies the extra frames.
   - Calibrate anatomical head/torso scale to `idle` and verify across every animation with [audit_world_scales.py](../scripts/audit_world_scales.py) instead of forcing every pose bbox to a fixed height.
2. **`defend.skel` Dual-Animation, Static `defend` & Zero-New-PNG Mode Aliases**:
   - DD1's `defend` skeleton stores **both** `defend` and `death` animations inside one `.skel` file (`<hero>.sprite.defend.skel`). Never overwrite `defend.skel` with a single-clip export that drops the `death` timeline.
   - **Empirically Verified Static `defend` Contract (18/18 Official Vanilla + DLC Heroes)**: DD1 plays `defend` with **`loop = true`** across the entire `~1.2–1.8s` dodge/hit slide while the C++ engine drives recoil translation and hit-shake directly. Placing non-zero bone recoil curves (`T_TRANSLATE`/`T_ROTATE` with `dur > 0`) inside `defend` or `defend_<mode>` causes visible mid-dodge loop snapping/jitter. Keep `defend` and all `defend_<mode>` clips as **`dur = 0.000s` steady poses (`bones: []`)**, while keeping subtle bone `20` directional lunge/recoil curves on one-shot `attack_*` clips and preserving the fade/sink timeline on `death`.
   - **Zero-New-PNG Auxiliary Mode Aliases**: For multi-mode heroes (e.g., 4-mode state machines where auxiliary modes share visual artwork with a base or empowered mode), add alias animation entries (`combat_<aux_mode>` copying `combat_<src_mode>` inside `combat.skel`, and steady `dur = 0.000s` `defend_<aux_mode>` inside `defend.skel`) with **zero new PNGs and zero extra atlas pages**. Pack visually distinct combat modes into one shelf-packed `<= 3072x2048` `combat.atlas`/`.skel` with strict frame-0 crown-to-sole parity.
3. **Multi-Mode `T_SCALE` Relative Keyframe Invariant**:
   - Bone scale keyframes (`T_SCALE`) in Spine `.skel` animations must use **relative multipliers** (`1.0 -> 1.015 -> 1.0`), never baking the global `root` scale (`1.065`) into animation keyframes, or mode transforms will double-scale and visibly bloat the hero.
4. **Resolve Sprites (`heroic` and `afflicted`)**:
   - `heroic` and `afflicted` skeletons typically use **3 layered mesh/attachment regions** (e.g., background aura, body, foreground halo/crown) rather than a single flat sprite.
   - Preserve the existing 3-layer `.skel` geometry and `.atlas` coordinates, and **preserve official DD1 vanilla sunburst halo (`heroic`) and iron crown (`afflicted`) regions verbatim by default** — replace only the hero body cutout region (do not AI-regenerate vanilla resolve crowns/halos unless intentionally redesigning them). When compositing vanilla resolve layers into external gallery cards, un-premultiply with `from_pma()` first so starbursts/halos don't carry dark fringes, then convert mod sheets back with `to_pma()`.
5. **Single-Source-of-Truth VFX Split**:
   - Never place the same slash, impact, or beam graphic in **both** `attack_*.skel` (`fx_overlay`) and `.art.darkest` (`.fx`) — DD1 renders both simultaneously, causing duplicate stacked effects (e.g., two identical swords/strikes) or pasted-on bursts covering the hero's chest.
   - `.art.darkest` `.fx` owns slashes, beams, rings, and target impacts (paired with `.area_pos_offset` / `.target_area_pos_offset` for wide beams/lunges); reserve `attack_*.skel` `fx_overlay` strictly for performer-attached motion elements (dash afterimage, local muzzle flash) or omit `fx_overlay` completely.
6. **3-Part Full-Rank Beam FX Assembly**:
   - When building long horizontal beams or piercing thrusts, never stretch the entire graphic horizontally. Composite: un-stretched left muzzle + stretched clean horizontal shaft band + stamped un-stretched arc/ring accents + un-stretched right spearhead, feathering only the shaft-overlap bands (`12–14px` alpha ramps) to eliminate vertical seams.
7. **Static Cel Motion Curves (One-Shot Attacks vs. Static `defend`)**:
   - Apply subtle directional lunge/recoil curves (`T_TRANSLATE` / `T_ROTATE` on bone `20`) to one-shot `attack_*` static cels so strikes feel responsive in-game, **never** to looped `defend` / `defend_<mode>` (which must stay `dur = 0.000s`, `bones: []`; see item 2).
8. **True Multi-Skin Palette Variants (`A/B/C/D`) & Programmatic Icon Derivation**:
   - Avoid shipping four byte-identical copies of `<hero>_A`; derive distinct `_B/_C/_D` variants in straight-alpha Python (controlled hue/tint shift on cloak, armor trim, or sashes while masking out pure-black ink and skin tones) before calling `to_pma()`, and verify **4/4 distinct SHA-256 hashes** across `_A/_B/_C/_D`. [grade_mod_sprites.py](../scripts/grade_mod_sprites.py) defaults to `--skins A` and grades each specified skin independently from per-skin backups so `_B/_C/_D` variants are never overwritten unless `--sync-to-skins` is explicitly passed.
   - For empowered/morphed combat skill icons (`72x72` RGBA), derive them programmatically in straight alpha from the base high-res icon crop — preserving the exact tarnished dark-iron square frame and black ink lines while remapping only the glowing core hue before `to_pma()` (`0` external credits, pixel-aligned icon morph in combat).
9. **UI, Town Event & Custom Resolve Badge Budgets**:
   - **Town Event Art & Parchment Copy**: Size `campaign/town/town_event/town_event.image_<event_id>.png` to **`500x240`** (vanilla DD1 standard). Keep `town_event_description_<event_id>` concise (**CJK `<= ~59 chars` / 3–4 lines, EN `<= ~170 chars`**) so text stays cleanly inside the vanilla parchment scroll without vertical overflow.
   - **Custom Resolve Status Tray Badges**: For custom `trait_library` afflictions/virtues, supply `24x24` PMA RGBA icons at `overlays/tray_<trait_id>.png` (`0.0%` PMA overflow).

---

## 5. `modfiles.txt`, Local Mirror & Steam Workshop CLI Upload

### `modfiles.txt` Format
Regenerate via [update_modfiles.py](../scripts/update_modfiles.py):
- Line format: `<relative_path_with_forward_slashes> <byte_size>`
- Sorted lexicographically by relative path.
- UTF-8 **without BOM**, `LF` (`\n`) line endings.
- **Exclude** `modfiles.txt` itself, any `starting_save` path, and `.log` files (Workshop validation rejects `starting_save` uploads).

### Local Game Verification vs. Clean Workshop Staging
- **Strict Directory Separation**: Keep the Workshop staging folder (`mod/`) strictly clean — **0** `starting_save/` files, **0** `.log` files, **0** gallery/preview PNGs, and a freshly rebuilt `mod/modfiles.txt`.
- **Local Playtest Mirror**: Mirror `mod/` into `<DarkestDungeon>\mods\<ModFolderName>` (e.g., via `robocopy /MIR ... /XF modfiles.txt`) **excluding `modfiles.txt`** during local development testing so `Darkest.exe` directly loads loose local edits AND optional dev `scripts/starting_save/persist.*.json` test saves (inject dev saves ONLY into the local `mods/<ModFolderName>/` mirror, never into `mod/`).
- **Preserve `<PublishedFileId>`**: When generating `mod/project.xml` via script, emit `<PublishedFileId/>` for initial upload and automatically preserve any existing non-zero `<PublishedFileId>` on subsequent regenerations so updates target the same Workshop item.

### Steam Workshop CLI Upload (`win32` Pitfall)
1. **Do NOT run** `<DarkestDungeon>\_windows\steam_workshop_upload.exe` directly — it fails with exit code `-1073741515` (`0xC0000135`, missing `steam_api.dll`, `SDL2.dll`, `libcurl.dll`).
2. **Always run** `<DarkestDungeon>\_windows\win32\steam_workshop_upload.exe` with the working directory set to `_windows\win32\`.
3. Because `steam_workshop_upload.exe` pauses at the end on `Press any key to continue . . .`, pipe an empty line so scripted uploads terminate cleanly with exit code `0`:

```powershell
$GAME = if ($env:DD1_GAME_ROOT) { $env:DD1_GAME_ROOT } else { "<DarkestDungeon>" }
Push-Location "$GAME\_windows\win32"
cmd /c "echo. | steam_workshop_upload.exe `"<ModRoot>\project.xml`""
Pop-Location
```

### Steam Workshop Description Limits & Infographic Split
- **UTF-8 Byte Ceiling**: Steam Workshop enforces an **8,000 UTF-8 byte** ceiling on `<ItemDescription>` (each Chinese character is 3 UTF-8 bytes) and `<= 255` UTF-8 bytes on `<ItemDescriptionShort>`. Always verify `len(desc.encode("utf-8")) < 7500` rather than Python `len(desc)`.
- **Gallery Skill Infographic Split**: For multi-mode or mechanically dense heroes, move verbose skill stat tables into bilingual gallery infographic cards (`1920x1080` with actual skill icons, DD1 hero `[4 3 2 1]` / enemy `[1 2 3 4]` rank circles, AoE bars, and cooldowns) and export unescaped plain-text BBCode (`workshop_description_bbcode.txt`) for quick web-page description edits without re-uploading mod files.
- **Steam BBCode Inline Pitfall**: On Steam Workshop pages, `[code]...[/code]` renders as a full-width multi-line block box and breaks inline sentences/bullets. Use `[b]` or plain text inline, and avoid literal `[...]` brackets inside `[b]...[/b]`.
- **2 MB Web Gallery Upload Limit**: Every PNG/GIF uploaded via Steam's `Add/Edit Images & Videos` must stay strictly `< 2 MB` (`2,097,152 B`). When a full-bleed `1920x1080` illustrated slide PNG approaches or exceeds 1.8 MB, export it as 4:4:4 JPEG (`quality=95, subsampling=0, optimize=True`) to retain full resolution at `~0.85–1.0 MB` without red/gold text chroma bleed.
- **Public Copy Hygiene**: Strip dev-only flags and local commands (e.g., `--with-test-save`, local deploy scripts) from both `project.xml` and rendered gallery slide text before publishing.
- **Tool Side Effects**: `steam_workshop_upload.exe` overwrites `mod/modfiles.txt`, writes `<PublishedFileId>` back into `mod/project.xml`, and runs DD1's built-in localization compiler (replacing `<prefix>_*.loc2` with `<PublishedFileId>_<lang>.loc2` for each `<language>` block defined in `localization/*.string_table.xml`). Verify `PublishedFileId`, exit code `0`, and zero `starting_save`/`.log` leaks in `modfiles.txt` after upload.

---

## 6. Custom Monster / Boss Asset Contracts

1. **Runtime `flipX=1` Facing Invariant**:
   - Darkest Dungeon mirrors enemy skeletons horizontally at runtime (`flipX=1`). Monster sprites in `mod/monsters/<id>/anim/` MUST be packed facing **RIGHT** (same as heroes), with right-facing local motion (`lunge_dx > 0`, `recoil_dx < 0`, `fx_dx > 0`). Flip them LEFT only when rendering offline QA lineup boards or preview GIFs.
2. **Mandatory Monster FX Attachment Bones**:
   - Scratch-built monster `.skel` skeletons must include `root`, `body`, `fxchest`, `fxhead`, `fxdot`, `fxskill`, and `fxdeath` so status-effect icons, DoTs, and hit impacts anchor cleanly in combat.
3. **Monster Variant `tint.png` LUTs**:
   - Each `<monster>_A`, `<monster>_B`, `<monster>_C` skin directory requires a `16x256` RGB 3D color LUT (`tint.png`) with exact identity endpoints `arr[0, 0] = (0, 0, 0)` and `arr[255, 15] = (255, 255, 255)`.
4. **Spectral / Mirror Clone Variant Recolor**:
   - Generate phantom/mirror clones cheaply in straight alpha by protecting pure-black DD1 ink outlines via a luminance ramp (`ink_keep = clip((lum - 0.08) / 0.20, 0, 1)`) while shifting midtone/highlight hue and scaling alpha (`~0.76`).
