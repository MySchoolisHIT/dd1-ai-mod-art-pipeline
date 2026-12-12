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
3. **Distinguish H.264 interior compression holes from sky-blue costume gems**:
   - Compressed video often leaves enclosed dark/royal-blue spots inside cape tears or under-arm gaps.
   - Royal-blue screen holes satisfy `((b - g) > 95.0) & ((g - r) < 30.0) & (dist < 110.0)`.
   - Cyan/sapphire hilt gems have elevated green relative to red (`(g - r) >= 30.0`), keeping them opaque while punching interior holes cleanly.
4. **True background color unmixing + channel despill + fringe attenuation**:
   - Unmix: `fg = clip((rgb - (1 - a) * bg) / max(a, 0.12), 0, 255)`
   - Despill: clamp the keyed channel (`B` for blue screen, `G` for green screen) to `max` of the other two channels.
   - Gently attenuate low-alpha outer pixels (`alpha < 0.75`) by `alpha / 0.75`, and zero RGB when `alpha <= 0.01`.

### Pillow RGBA→P GIF Palette Corruption Pitfall & Grading Preset Split
- **Pillow GIF bug**: Calling `im.convert("P", palette=Image.ADAPTIVE)` directly on an `"RGBA"` image can corrupt adaptive palette entries (turning sprites bright red on opaque backgrounds). Always convert `.convert("RGB").convert("P", palette=Image.ADAPTIVE, ...)` before saving GIFs.
- **Grading Preset Split (`dd1_grade.py`)**: Use `post_heavy_v2` (`shadow_thresh=74, shadow_power=2.9`) on transparent character sprites/flipbooks (with `anim_grain=0.08` frame-locked across flipbooks and `static_grain=0.12` on static cels, skipping `floor`, `fx_overlay`, `fx/`, and `72x72` UI icons). Use `cover_dd1` (`shadow_thresh=54, shadow_power=2.35`) on full-scene covers (`preview_icon.png`, `<hero>_guild_header.png`, keyart banners) so dark background stone/architecture stays legible instead of crushing to flat black. Pass `--emissive-hue <cool_cyan|warm_gold|crimson|fel_green|auto|none>` to match each hero's glowing VFX palette instead of assuming cyan/violet.

---

## 3. Spine 2.1.27 Scale, Anchoring & Atlas Limits

### Atlas Dimension Ceiling
- Keep packed flipbook spritesheet dimensions strictly **`<= 3072 x 2048`**.
- For wide poses like `combat` (e.g., 28 frames), pack into a wider grid (up to width `3072`, such as 7x4) and tune `--target-h` (e.g., `405` instead of `430`) if height approaches `2048`.

### Scale & Feet Anchoring
Standardized scale ensures newly reworked sprites match vanilla and community heroes without floating or dwarfing:
- Template `.skel` `root` bone scale: **`1.065`**
- Attachment Spine scale factor (`--sp-scale`): **`0.645`**
- Horizontal alignment: compute `feet_band_cx` (mean X of opaque pixels in the bottom 12% of the hero bounding box) for every frame; anchor vertical `y1` to median feet Y, clamp large horizontal drift (`> 6px`) unless `--no-x-clamp` is set (useful for wide asymmetrical lunges), and place frame 0 feet centroid over Spine `(0, 0)` via:
  - `x_sp = (cell_w / 2.0 - feet_cx_in_cell) * sp_scale`
  - `y_sp = (h_sp / 2.0) - 4.0`
- Ground shadow (`floor`): `178.5 x 31.5` Spine units centered at `(0.0, 0.0)` in slot `0`.
- Always verify every generated `.skel` with a `spine21.parse(open(skel_path, "rb").read())` round-trip check.

---

## 4. Static Cels, `defend`/`death` & Three-Layer Resolve Contracts

1. **Attack Poses, `camp`, and `investigate`**:
   - Inherit the hero's existing DD1 `.skel` bone `20` motion/camera curves and add a static character attachment + an `fx_overlay` slot animated with RGBA fade keys rather than generating fragile bone rigs.
   - Maintain per-action visual scale consistency against `idle` height (~430px).
2. **`defend.skel` Dual-Animation & Mode Alias Contract**:
   - DD1's `defend` skeleton stores **both** `defend` and `death` animations inside one `.skel` file (`<hero>.sprite.defend.skel`). Never overwrite `defend.skel` with a single-clip export that drops the `death` timeline.
   - For multi-mode heroes, preserve `defend`, `death`, **and** all `defend_<mode>` clip aliases inside `defend.skel` (and pack `combat`, `combat_<modeA>`, `combat_<modeB>` into one shelf-packed `<= 3072x2048` `combat.atlas`/`.skel` with strict frame-0 crown-to-sole `target_h` parity across modes).
3. **Multi-Mode `T_SCALE` Relative Keyframe Invariant**:
   - Bone scale keyframes (`T_SCALE`) in Spine `.skel` animations must use **relative multipliers** (`1.0 -> 1.015 -> 1.0`), never baking the global `root` scale (`1.065`) into animation keyframes, or mode transforms will double-scale and visibly bloat the hero.
4. **Resolve Sprites (`heroic` and `afflicted`)**:
   - `heroic` and `afflicted` skeletons typically use **3 layered mesh/attachment regions** (e.g., background aura, body, foreground halo/crown) rather than a single flat sprite.
   - Preserve the existing 3-layer `.skel` geometry and `.atlas` coordinates; replace only the backing PNG regions (hero cutout + halo/crown panels) cleanly centered/fitted into each existing atlas bounding box, then convert the whole sheet with `to_pma()`.

---

## 5. `modfiles.txt`, Local Mirror & Steam Workshop CLI Upload

### `modfiles.txt` Format
Regenerate via [update_modfiles.py](../scripts/update_modfiles.py):
- Line format: `<relative_path_with_forward_slashes> <byte_size>`
- Sorted lexicographically by relative path.
- UTF-8 **without BOM**, `LF` (`\n`) line endings.
- **Exclude** `modfiles.txt` itself and any `starting_save` path (Workshop validation rejects `starting_save` uploads).

### Local Game Verification
Mirror `mod/` into `<DARKEST_DUNGEON_DIR>\mods\<ModFolderName>` (e.g., via `robocopy /MIR`) **excluding `modfiles.txt`** during local development testing so the game loads loose local edits immediately.

### Steam Workshop CLI Upload (`win32` Pitfall)
1. **Do NOT run** `<DARKEST_DUNGEON_DIR>\_windows\steam_workshop_upload.exe` directly — it fails with exit code `-1073741515` (`0xC0000135`, missing `steam_api.dll`, `SDL2.dll`, `libcurl.dll`).
2. **Always run** `<DARKEST_DUNGEON_DIR>\_windows\win32\steam_workshop_upload.exe` with the working directory set to `_windows\win32\`.
3. Because `steam_workshop_upload.exe` pauses at the end on `Press any key to continue . . .`, pipe an empty line so scripted uploads terminate cleanly with exit code `0`:

```powershell
Push-Location "<DARKEST_DUNGEON_DIR>\_windows\win32"
cmd /c "echo. | steam_workshop_upload.exe `"<MOD_ROOT>\project.xml`""
Pop-Location
```

### Steam Workshop Description Limits & Infographic Split
- **UTF-8 Byte Ceiling**: Steam Workshop enforces an **8,000 UTF-8 byte** ceiling on `<ItemDescription>` (each Chinese character is 3 UTF-8 bytes) and `<= 255` UTF-8 bytes on `<ItemDescriptionShort>`. Always verify `len(desc.encode("utf-8")) < 7500` rather than Python `len(desc)`.
- **Gallery Skill Infographic Split**: For multi-mode or mechanically dense heroes, move verbose skill stat tables into bilingual gallery infographic cards (`1680x1060` with actual skill icons, DD1 hero `[4 3 2 1]` / enemy `[1 2 3 4]` rank circles, AoE bars, and cooldowns) and export unescaped plain-text BBCode (`workshop_description_bbcode.txt`) for quick web-page description edits without re-uploading mod files.
- **Tool Side Effect**: `steam_workshop_upload.exe` overwrites `mod/modfiles.txt` and `mod/project.xml` during submission.
