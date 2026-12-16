"""DD1 Route B value/shadow/parchment-grain grading helpers (straight-alpha RGBA).

Designed for Darkest Dungeon 1 hero sprites & flipbooks prior to PMA conversion:
- Expands dark ink/shadow coverage into DD1's ~50-60% range without crushing emissive VFX.
- Compresses overly bright midtones/highlights into weathered parchment values.
- Applies deterministic, frame-locked organic brush/paper grain (preventing flipbook flicker).
- Protects glowing emissive VFX across configurable hue presets without crushing them.
"""
import numpy as np
from PIL import Image, ImageFilter

EMISSIVE_HUES = ("cool_cyan", "warm_gold", "crimson", "fel_green", "auto", "none")

PRESETS = {
    "none": None,
    "dark_lift": {
        "shadow_thresh": 22.0,
        "shadow_power": 1.45,
        "mid_gamma": 0.88,
        "hi_cap": 226.0,
        "warm_grime": 0.05,
        "static_grain": 0.08,
        "anim_grain": 0.05,
    },
    "dark_preserve": {
        "shadow_thresh": 26.0,
        "shadow_power": 1.55,
        "mid_gamma": 1.00,
        "hi_cap": 220.0,
        "warm_grime": 0.06,
        "static_grain": 0.08,
        "anim_grain": 0.05,
    },
    "subtle": {
        "shadow_thresh": 42.0,
        "shadow_power": 2.00,
        "mid_gamma": 1.07,
        "hi_cap": 212.0,
        "warm_grime": 0.10,
        "static_grain": 0.09,
        "anim_grain": 0.06,
    },
    "subtle_dark": {
        "shadow_thresh": 47.0,
        "shadow_power": 2.15,
        "mid_gamma": 1.10,
        "hi_cap": 208.0,
        "warm_grime": 0.11,
        "static_grain": 0.09,
        "anim_grain": 0.06,
    },
    "medium_dark": {
        "shadow_thresh": 52.0,
        "shadow_power": 2.30,
        "mid_gamma": 1.13,
        "hi_cap": 204.0,
        "warm_grime": 0.12,
        "static_grain": 0.10,
        "anim_grain": 0.065,
    },
    "balanced": {
        "shadow_thresh": 64.0,
        "shadow_power": 2.6,
        "mid_gamma": 1.18,
        "hi_cap": 196.0,
        "warm_grime": 0.14,
        "static_grain": 0.10,
        "anim_grain": 0.07,
    },
    "post_heavy_v2": {
        "shadow_thresh": 74.0,
        "shadow_power": 2.9,
        "mid_gamma": 1.34,
        "hi_cap": 164.0,
        "warm_grime": 0.18,
        "static_grain": 0.12,
        "anim_grain": 0.08,
    },
    "cover_dd1": {
        "shadow_thresh": 54.0,
        "shadow_power": 2.35,
        "mid_gamma": 1.34,
        "hi_cap": 158.0,
        "warm_grime": 0.18,
        "static_grain": 0.10,
        "anim_grain": 0.08,
    },
}


def compute_emissive_mask(rgb, alpha, emissive_hue="none"):
    """Detect glowing emissive VFX & nearby hot cores while excluding dark base cloth."""
    if emissive_hue not in EMISSIVE_HUES:
        raise ValueError(f"Unknown emissive_hue: {emissive_hue}")
    if emissive_hue == "none":
        return np.zeros(alpha.shape, dtype=np.float32)

    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1.0), 0.0)
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b

    if emissive_hue == "cool_cyan":
        cool_glow = (
            (alpha > 20)
            & (mx > 130.0)
            & (sat > 0.24)
            & ((b - r > 32.0) | ((g - r > 22.0) & (b > r + 15.0)))
        )
        violet_arc = (
            (alpha > 20)
            & (mx > 145.0)
            & (b > 140.0)
            & (b - g > 10.0)
            & (b - r > 28.0)
            & (sat > 0.30)
        )
        seed = cool_glow | violet_arc
        core_ok = b >= r - 6.0
        core_lum = 195.0
    elif emissive_hue == "warm_gold":
        seed = (
            (alpha > 20)
            & (mx > 145.0)
            & (sat > 0.34)
            & (r > g)
            & (g >= b)
            & ((r - b) > 45.0)
        )
        core_ok = r >= b
        core_lum = 195.0
    elif emissive_hue == "crimson":
        seed = (
            (alpha > 20)
            & (mx > 140.0)
            & (sat > 0.38)
            & ((r - g) > 45.0)
            & ((r - b) > 45.0)
        )
        core_ok = r >= g
        core_lum = 190.0
    elif emissive_hue == "fel_green":
        seed = (
            (alpha > 20)
            & (mx > 130.0)
            & (sat > 0.32)
            & ((g - r) > 28.0)
            & ((g - b) > 24.0)
        )
        core_ok = g >= r - 6.0
        core_lum = 195.0
    else:  # "auto"
        seed = (alpha > 20) & (mx > 160.0) & (sat > 0.45)
        core_ok = np.ones_like(lum, dtype=bool)
        core_lum = 205.0

    near_glow = (
        np.asarray(
            Image.fromarray((seed.astype(np.uint8) * 255), "L").filter(
                ImageFilter.MaxFilter(21)
            )
        )
        > 0
    )
    white_core = (alpha > 20) & near_glow & (lum > core_lum) & core_ok
    combined = seed | white_core

    feathered = Image.fromarray((combined.astype(np.uint8) * 255), "L").filter(
        ImageFilter.GaussianBlur(2.0)
    )
    return (np.asarray(feathered).astype(np.float32) / 255.0).clip(0.0, 1.0)


def make_locked_grain(h, w, seed=42):
    """Generate deterministic coarse + medium smoothed brush/parchment grain in [-1, 1]."""
    rng = np.random.default_rng(seed)
    n_coarse = rng.normal(0.0, 1.0, (max(8, h // 6), max(8, w // 6))).astype(np.float32)
    im_coarse = Image.fromarray(
        np.clip((n_coarse * 42.0 + 128.0), 0, 255).astype(np.uint8), "L"
    )
    im_coarse = im_coarse.resize((w, h), Image.BICUBIC).filter(
        ImageFilter.GaussianBlur(1.2)
    )

    n_med = rng.normal(0.0, 1.0, (max(16, h // 2), max(16, w // 2))).astype(np.float32)
    im_med = Image.fromarray(
        np.clip((n_med * 36.0 + 128.0), 0, 255).astype(np.uint8), "L"
    )
    im_med = im_med.resize((w, h), Image.BICUBIC)

    g_coarse = (np.asarray(im_coarse).astype(np.float32) - 128.0) / 128.0
    g_med = (np.asarray(im_med).astype(np.float32) - 128.0) / 128.0
    return 0.65 * g_coarse + 0.35 * g_med


def apply_dd1_grade(
    im,
    preset="post_heavy_v2",
    grain_strength=None,
    locked_grain=None,
    protect_emissive=True,
    emissive_hue="none",
    seed=42,
    shadow_thresh=None,
    shadow_power=None,
    mid_gamma=None,
    hi_cap=None,
    warm_grime=None,
):
    """Apply DD1 Route B grading to a straight-alpha RGBA image and return a new straight-alpha RGBA image."""
    if preset not in PRESETS:
        raise ValueError(f"Unknown DD1 grade preset: {preset}")
    cfg = PRESETS[preset]
    if cfg is None:
        return im.convert("RGBA").copy()

    shadow_thresh = float(cfg["shadow_thresh"] if shadow_thresh is None else shadow_thresh)
    shadow_power = float(cfg["shadow_power"] if shadow_power is None else shadow_power)
    mid_gamma = float(cfg["mid_gamma"] if mid_gamma is None else mid_gamma)
    hi_cap = float(cfg["hi_cap"] if hi_cap is None else hi_cap)
    warm_grime = float(cfg["warm_grime"] if warm_grime is None else warm_grime)
    g_strength = cfg["static_grain"] if grain_strength is None else float(grain_strength)

    arr = np.asarray(im.convert("RGBA")).astype(np.float32)
    rgb = arr[..., :3].copy()
    alpha = arr[..., 3]
    mask = alpha > 0
    h, w = alpha.shape

    lum = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    safe_lum = np.maximum(lum, 1e-4)

    shadow_t = np.clip(lum / shadow_thresh, 0.0, 1.0)
    shadow_gain = np.where(lum < shadow_thresh, shadow_t ** (shadow_power - 1.0), 1.0)
    near_shadow = np.clip(
        (lum - shadow_thresh * 0.65) / (shadow_thresh * 0.65), 0.0, 1.0
    )
    crush_factor = np.where(
        lum < shadow_thresh, shadow_gain * (0.18 + 0.82 * near_shadow), 1.0
    )

    norm_l = np.clip(lum / 255.0, 0.0, 1.0)
    curved_l = (norm_l ** mid_gamma) * 255.0
    knee = hi_cap * 0.72
    over = np.maximum(curved_l - knee, 0.0)
    compressed_l = np.where(
        curved_l > knee,
        knee
        + (hi_cap - knee) * (1.0 - np.exp(-over / max(1.0, (255.0 - knee) * 0.55))),
        curved_l,
    )

    target_lum = compressed_l * crush_factor
    graded = np.clip(rgb * (target_lum / safe_lum)[..., None], 0.0, 255.0)

    bright_w = np.clip((target_lum - 30.0) / 140.0, 0.0, 1.0)[..., None]
    parchment_tint = np.array([0.96, 0.92, 0.83], dtype=np.float32)
    graded = graded * (
        1.0 - warm_grime * bright_w + warm_grime * bright_w * parchment_tint
    )

    if g_strength > 0:
        grain = (
            locked_grain
            if locked_grain is not None
            else make_locked_grain(h, w, seed=seed)
        )
        lit_mask = np.clip((target_lum - 24.0) / 28.0, 0.0, 1.0)
        graded = np.clip(
            graded * (1.0 + g_strength * grain[..., None] * lit_mask[..., None]),
            0.0,
            255.0,
        )

    if protect_emissive and emissive_hue != "none":
        emask = compute_emissive_mask(rgb, alpha, emissive_hue=emissive_hue)
        graded = graded * (1.0 - emask[..., None]) + rgb * emask[..., None]

    out = np.zeros_like(arr, dtype=np.uint8)
    out[..., :3] = np.where(mask[..., None], np.round(graded).clip(0, 255), 0).astype(
        np.uint8
    )
    out[..., 3] = alpha.astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def measure_luminance_stats(im, alpha_thresh=20):
    """Measure non-transparent luminance stats (mean, median, p90, % near-black/shadow) of a straight-alpha RGBA image."""
    arr = np.asarray(im.convert("RGBA")).astype(np.float32)
    mask = arr[..., 3] > alpha_thresh
    if not np.any(mask):
        return {"mean": 0.0, "p50": 0.0, "p90": 0.0, "dark25_pct": 100.0, "dark64_pct": 100.0}
    lum = (0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2])[mask]
    return {
        "mean": float(lum.mean()),
        "p50": float(np.percentile(lum, 50)),
        "p90": float(np.percentile(lum, 90)),
        "dark25_pct": float(100.0 * (lum < 25.0).mean()),
        "dark64_pct": float(100.0 * (lum < 64.0).mean()),
    }


def recommend_dd1_preset(im):
    """Suggest a starting DD1 grade preset using bimodal luminance diagnostics (mean, p50, dark25, dark64).

    Distinguishes genuinely dark-ink monsters (low mean AND low p50) from soft mid-grey/painterly renders
    that have moderate mean/dark64 but elevated p50, preventing inverted preset recommendations.
    """
    st = measure_luminance_stats(im)
    mean, p50, d25, d64 = st["mean"], st["p50"], st["dark25_pct"], st["dark64_pct"]
    if mean <= 26.0 and p50 <= 12.0:
        return "dark_lift"
    if (mean <= 36.0 and p50 <= 14.0) or (d64 >= 80.0 and p50 <= 12.0 and d25 >= 58.0):
        return "dark_preserve"
    if mean <= 44.0:
        return "subtle_dark" if p50 >= 16.0 else "subtle"
    if mean <= 52.0:
        return "medium_dark"
    if mean <= 60.0:
        return "balanced"
    return "post_heavy_v2"
