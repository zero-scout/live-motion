#!/usr/bin/env python3
"""
live-motion v2.0 — Step 4 (Mode B): Universal Multi-Plane Stagecraft Director Engine.

Turns layered environments + independent RGBA actors/props into cinematic 60fps One-Shot
films across ANY art style (anime, mixed-media, photography, cyberpunk, oil painting,
paper-cut diorama, editorial collage).

Features:
  - Per-layer independent keyframe choreography (entrance/exit, gate-open parting walls,
    vehicle/character travel, same-stage pose swaps A -> B)
  - Universal cinematic camera moves + soft optional vignette
  - 5 style-agnostic cinema transitions: mist_glide | organic_wipe | whip_pan | curtain_part | dissolve
  - 6 pluggable overlay modules: editorial_card | paper_scroll | cinema_subtitle |
    spline_text | title_reveal (horizontal or vertical + stamp) | starfield_sweep
  - Automatic contact sheet QA export
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from align import find_system_font
from render import composite_frame, load_scene_layers


def apply_ease(u: float, mode: str = "ease_in_out") -> float:
    u = max(0.0, min(1.0, float(u)))
    if mode == "ease_in_out":
        return 3.0 * u * u - 2.0 * u * u * u
    if mode == "ease_out":
        return 1.0 - (1.0 - u) ** 3
    if mode == "ease_in":
        return u ** 3
    if mode == "quad_out":
        return 1.0 - (1.0 - u) ** 2
    return u


def evaluate_layer_track(lcfg: dict, local_t: float, scene_dur: float) -> dict:
    """Evaluate independent per-layer stagecraft transform (x, y, scale, rot, opacity, flip_x)."""
    # 1. Explicit keyframe list: [{"t": 0.0, "x": -300, "scale": 0.7, "opacity": 0, "ease": "ease_out"}, ...]
    kfs = lcfg.get("keyframes")
    if kfs and len(kfs) >= 1:
        kfs_sorted = sorted(kfs, key=lambda k: float(k["t"]))
        if local_t <= float(kfs_sorted[0]["t"]):
            k0 = kfs_sorted[0]
            return {
                "x": float(k0.get("x", 0.0)),
                "y": float(k0.get("y", 0.0)),
                "scale": float(k0.get("scale", 1.0)),
                "rot": float(k0.get("rot", 0.0)),
                "opacity": float(k0.get("opacity", 1.0)),
                "flip_x": bool(k0.get("flip_x", lcfg.get("flip_x", False))),
            }
        if local_t >= float(kfs_sorted[-1]["t"]):
            k1 = kfs_sorted[-1]
            return {
                "x": float(k1.get("x", 0.0)),
                "y": float(k1.get("y", 0.0)),
                "scale": float(k1.get("scale", 1.0)),
                "rot": float(k1.get("rot", 0.0)),
                "opacity": float(k1.get("opacity", 1.0)),
                "flip_x": bool(k1.get("flip_x", lcfg.get("flip_x", False))),
            }
        for i in range(len(kfs_sorted) - 1):
            a, b = kfs_sorted[i], kfs_sorted[i + 1]
            ta, tb = float(a["t"]), float(b["t"])
            if ta <= local_t <= tb:
                u = (local_t - ta) / max(1e-5, tb - ta)
                eu = apply_ease(u, b.get("ease", lcfg.get("ease", "ease_in_out")))
                return {
                    "x": float(a.get("x", 0.0)) + (float(b.get("x", 0.0)) - float(a.get("x", 0.0))) * eu,
                    "y": float(a.get("y", 0.0)) + (float(b.get("y", 0.0)) - float(a.get("y", 0.0))) * eu,
                    "scale": float(a.get("scale", 1.0)) + (float(b.get("scale", 1.0)) - float(a.get("scale", 1.0))) * eu,
                    "rot": float(a.get("rot", 0.0)) + (float(b.get("rot", 0.0)) - float(a.get("rot", 0.0))) * eu,
                    "opacity": float(a.get("opacity", 1.0)) + (float(b.get("opacity", 1.0)) - float(a.get("opacity", 1.0))) * eu,
                    "flip_x": bool(a.get("flip_x", lcfg.get("flip_x", False))),
                }

    # 2. Concise shorthand tracks: enter_at / exit_at / fade_in / fade_out / x_track / y_track / scale_track / rot_track
    enter_at = float(lcfg.get("enter_at", 0.0))
    exit_at = float(lcfg.get("exit_at", scene_dur + 1.0))
    fade_in = float(lcfg.get("fade_in", 0.0))
    fade_out = float(lcfg.get("fade_out", 0.0))

    if local_t < enter_at or local_t > exit_at:
        return {"x": 0.0, "y": 0.0, "scale": 1.0, "rot": 0.0, "opacity": 0.0, "flip_x": bool(lcfg.get("flip_x", False))}

    op = 1.0
    if fade_in > 1e-4 and local_t < enter_at + fade_in:
        op *= apply_ease((local_t - enter_at) / fade_in, "ease_out")
    if fade_out > 1e-4 and local_t > exit_at - fade_out:
        op *= apply_ease((exit_at - local_t) / fade_out, "ease_out")

    t_start = float(lcfg.get("move_start", enter_at))
    t_end = float(lcfg.get("move_end", min(exit_at, scene_dur)))
    u = (local_t - t_start) / max(1e-4, t_end - t_start)
    eu = apply_ease(u, lcfg.get("ease", "ease_in_out"))

    def lerp_pair(key: str, default: float) -> float:
        pair = lcfg.get(key)
        if not pair:
            return default
        return float(pair[0]) + (float(pair[1]) - float(pair[0])) * eu

    return {
        "x": lerp_pair("x_track", 0.0),
        "y": lerp_pair("y_track", 0.0),
        "scale": lerp_pair("scale_track", 1.0),
        "rot": lerp_pair("rot_track", 0.0),
        "opacity": op,
        "flip_x": bool(lcfg.get("flip_x", False)),
    }


def apply_vignette(frame: np.ndarray, strength: float) -> np.ndarray:
    if strength <= 1e-4:
        return frame
    h, w = frame.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # Soft top/bottom theatrical framing + subtle radial edge darkening
    rx = (xx - w * 0.5) / (w * 0.58)
    ry = (yy - h * 0.5) / (h * 0.56)
    r2 = np.clip(rx * rx + ry * ry - 0.38, 0.0, 1.5)
    bottom_mist = np.clip((yy / h - 0.80) / 0.22, 0.0, 1.0) ** 1.6
    dark = np.clip(1.0 - strength * (0.42 * r2 + 0.55 * bottom_mist), 0.18, 1.0)
    return np.clip(frame.astype(np.float32) * dark[:, :, None], 0, 255).astype(np.uint8)


def precompute_organic_field(h: int, w: int, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    field = np.zeros((h, w), dtype=np.float32)
    for scale, weight in [(96, 0.52), (42, 0.32), (16, 0.16)]:
        gh, gw = max(4, h // scale), max(4, w // scale)
        up = cv2.resize(rng.uniform(0.0, 1.0, (gh, gw)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
        field += up * weight
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dist = np.hypot((xx - w * 0.5) / (w * 0.65), (yy - h * 0.5) / (h * 0.65))
    combined = 0.55 * dist + 0.45 * field
    return (combined - float(combined.min())) / max(1e-5, float(combined.max() - combined.min()))


def blend_transition(
    frame_a: np.ndarray,
    frame_b: np.ndarray,
    u: float,
    tr_cfg: dict,
    organic_field: np.ndarray,
) -> np.ndarray:
    t_type = tr_cfg.get("type", "mist_glide")
    direction = tr_cfg.get("direction", "left")
    eu = apply_ease(u, "ease_in_out")
    h, w = frame_a.shape[:2]
    fa, fb = frame_a.astype(np.float32), frame_b.astype(np.float32)

    if t_type == "organic_wipe":
        thresh = -0.14 + 1.28 * eu
        mask = np.clip((thresh - organic_field) / 0.11, 0.0, 1.0)
        rim_s = float(tr_cfg.get("rim_strength", 0.35))
        rim_col = np.array(tr_cfg.get("rim_color", [32, 42, 52]), dtype=np.float32)
        rim = np.exp(-0.5 * ((organic_field - thresh) / 0.028) ** 2) * math.sin(math.pi * eu) * rim_s
        out = fa * (1.0 - mask[:, :, None]) + fb * mask[:, :, None]
        out = out * (1.0 - rim[:, :, None]) + rim_col * rim[:, :, None]
        return np.clip(np.round(out), 0, 255).astype(np.uint8)

    if t_type == "mist_glide":
        sign = -1.0 if direction == "left" else 1.0
        sa = int(round(sign * eu * w * 0.28))
        sb = int(round(sign * (eu - 1.0) * w * 0.28))
        wa = cv2.warpAffine(fa, np.array([[1, 0, sa], [0, 1, 0]], dtype=np.float32), (w, h), borderMode=cv2.BORDER_REPLICATE)
        wb = cv2.warpAffine(fb, np.array([[1, 0, sb], [0, 1, 0]], dtype=np.float32), (w, h), borderMode=cv2.BORDER_REPLICATE)
        xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
        sweep = (1.0 - xx) if direction == "left" else xx
        edge = np.clip((eu * 1.35 - sweep) / 0.36, 0.0, 1.0)
        mist = math.sin(math.pi * eu) * np.exp(-0.5 * ((sweep - eu) / 0.18) ** 2) * float(tr_cfg.get("mist_opacity", 0.45))
        tint = np.array(tr_cfg.get("tint", [235, 232, 224]), dtype=np.float32)
        out = wa * (1.0 - edge[:, :, None]) + wb * edge[:, :, None]
        out = out * (1.0 - mist[:, :, None]) + tint * mist[:, :, None]
        return np.clip(np.round(out), 0, 255).astype(np.uint8)

    if t_type == "whip_pan":
        # Fast directional motion-blurred camera whip
        blur_k = max(1, int(round(math.sin(math.pi * eu) * 28.0)) | 1)
        if direction in ("left", "right"):
            sign = -1.0 if direction == "left" else 1.0
            sa = int(round(sign * eu * w))
            sb = int(round(sign * (eu - 1.0) * w))
            canvas = np.zeros_like(fa)
            if sign < 0:
                cut = w + sa
                if cut > 0:
                    canvas[:, :cut] = fa[:, -sa:]
                if cut < w:
                    canvas[:, cut:] = fb[:, : w - cut]
            else:
                cut = sa
                if cut < w:
                    canvas[:, cut:] = fa[:, : w - cut]
                if cut > 0:
                    canvas[:, :cut] = fb[:, w - cut :]
            if blur_k > 1:
                kernel = np.zeros((1, blur_k), dtype=np.float32)
                kernel[0, :] = 1.0 / blur_k
                canvas = cv2.filter2D(canvas, -1, kernel)
            return np.clip(np.round(canvas), 0, 255).astype(np.uint8)
        else:
            sign = -1.0 if direction == "up" else 1.0
            sa = int(round(sign * eu * h))
            canvas = np.zeros_like(fa)
            if sign < 0:
                cut = h + sa
                if cut > 0:
                    canvas[:cut, :] = fa[-sa:, :]
                if cut < h:
                    canvas[cut:, :] = fb[: h - cut, :]
            else:
                cut = sa
                if cut < h:
                    canvas[cut:, :] = fa[: h - cut, :]
                if cut > 0:
                    canvas[:cut, :] = fb[h - cut :, :]
            if blur_k > 1:
                kernel = np.zeros((blur_k, 1), dtype=np.float32)
                kernel[:, 0] = 1.0 / blur_k
                canvas = cv2.filter2D(canvas, -1, kernel)
            return np.clip(np.round(canvas), 0, 255).astype(np.uint8)

    if t_type == "curtain_part":
        # Left & right halves of Scene A slide cleanly outward, revealing Scene B beneath
        shift = int(round(eu * w * 0.55))
        half = w // 2
        out = fb.copy()
        if half - shift > 0:
            out[:, : half - shift] = fa[:, shift:half]
        if half + shift < w:
            out[:, half + shift :] = fa[:, half : w - shift]
        return np.clip(np.round(out), 0, 255).astype(np.uint8)

    return np.clip(np.round(fa * (1.0 - eu) + fb * eu), 0, 255).astype(np.uint8)


def cubic_bezier(p0, p1, p2, p3, t: float) -> tuple[float, float]:
    mt = 1.0 - t
    x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
    y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
    return x, y


def draw_overlays(frame: np.ndarray, overlays: list[dict], t_cur: float, base_dir: Path) -> np.ndarray:
    """Render pluggable style-agnostic overlays on RGBA canvas over frame."""
    if not overlays:
        return frame
    h, w = frame.shape[:2]
    active_ovs = [ov for ov in overlays if float(ov.get("start", 0.0)) <= t_cur <= float(ov.get("end", 999.0))]
    if not active_ovs:
        return frame

    base_img = Image.fromarray(frame).convert("RGBA")

    for ov in active_ovs:
        t0, t1 = float(ov.get("start", 0.0)), float(ov.get("end", 999.0))
        fi, fo = float(ov.get("fade_in", 0.45)), float(ov.get("fade_out", 0.45))
        alpha_ov = 1.0
        if fi > 1e-4 and t_cur < t0 + fi:
            alpha_ov *= apply_ease((t_cur - t0) / fi, "ease_out")
        if fo > 1e-4 and t_cur > t1 - fo:
            alpha_ov *= apply_ease((t1 - t_cur) / fo, "ease_out")
        alpha_ov *= float(ov.get("opacity", 1.0))
        if alpha_ov <= 1e-3:
            continue

        otype = ov.get("type", "editorial_card")
        custom_font = ov.get("font")
        if custom_font and not Path(custom_font).is_absolute():
            custom_font = str((base_dir / custom_font).resolve())
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)

        if otype == "starfield_sweep":
            # Organic diagonal stardust / glitter band sweeping cleanly across sky
            prog = apply_ease((t_cur - t0) / max(1e-4, float(ov.get("sweep_dur", 2.0))), "ease_out")
            rng = np.random.default_rng(int(ov.get("seed", 99)))
            x0, y0 = float(ov.get("p0", [0.05, 0.60])[0]) * w, float(ov.get("p0", [0.05, 0.60])[1]) * h
            x1, y1 = float(ov.get("p1", [0.95, 0.22])[0]) * w, float(ov.get("p1", [0.95, 0.22])[1]) * h
            tint_main = tuple(ov.get("tint", [236, 228, 200]))
            tint_gold = tuple(ov.get("accent", [222, 184, 96]))
            n_pts = int(ov.get("count", 160))
            ts = rng.uniform(0.0, 1.0, n_pts)
            spread = rng.normal(0.0, w * float(ov.get("spread", 0.06)), n_pts)
            sizes = rng.uniform(1.0, 4.2, n_pts)
            phases = rng.uniform(0.0, 6.28, n_pts)
            dx, dy = x1 - x0, y1 - y0
            ln = max(1.0, math.hypot(dx, dy))
            nx, ny = -dy / ln, dx / ln
            for k in range(n_pts):
                if ts[k] > prog:
                    continue
                px = x0 + dx * ts[k] + nx * spread[k]
                py = y0 + dy * ts[k] + ny * spread[k]
                tw = 0.45 + 0.55 * math.sin(t_cur * 3.8 + phases[k])
                edge_fade = min(1.0, (prog - ts[k]) * 5.0)
                a_pt = int(round(220 * alpha_ov * tw * edge_fade))
                col = tint_gold if (k % 5 == 0) else tint_main
                r = max(1, int(round(sizes[k])))
                if k % 11 == 0:
                    # Foil flake polygon
                    draw.polygon([(px - r, py), (px, py - r * 1.3), (px + r * 1.2, py), (px, py + r)], fill=(*col, a_pt))
                else:
                    draw.ellipse([px - r, py - r, px + r, py + r], fill=(*col, a_pt))

        elif otype in ("paper_scroll", "editorial_card"):
            text = ov.get("text", "")
            fsize = int(ov.get("font_size", 42))
            font = find_system_font(fsize, "serif" if otype == "paper_scroll" else "sans", custom_font)
            bbox = draw.textbbox((0, 0), text, font=font)
            tw_txt, th_txt = bbox[2] - bbox[0], bbox[3] - bbox[1]
            seal_txt = ov.get("seal_text", "")
            seal_w = (fsize + 14) if seal_txt else 0
            pad_x, pad_y = int(ov.get("pad_x", 36)), int(ov.get("pad_y", 18))
            bw = tw_txt + pad_x * 2 + seal_w
            bh = th_txt + pad_y * 2
            cx = int(round(float(ov.get("x", 0.5)) * w))
            cy = int(round(float(ov.get("y", 0.14)) * h))
            x0, y0, x1, y1 = cx - bw // 2, cy - bh // 2, cx + bw // 2, cy + bh // 2

            # Soft drop shadow
            sh_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            ImageDraw.Draw(sh_layer).rounded_rectangle(
                [x0 + 3, y0 + 5, x1 + 3, y1 + 5], radius=3 if otype == "paper_scroll" else 10,
                fill=(10, 12, 16, int(round(115 * alpha_ov))),
            )
            sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(7))
            base_img = Image.alpha_composite(base_img, sh_layer)

            bg_col = tuple(ov.get("bg_color", [239, 232, 214] if otype == "paper_scroll" else [248, 248, 246]))
            fg_col = tuple(ov.get("text_color", [32, 30, 28]))
            border_col = tuple(ov.get("border_color", [180, 165, 136] if otype == "paper_scroll" else [215, 218, 224]))
            a_bg = int(round((242 if otype == "paper_scroll" else 226) * alpha_ov))
            a_fg = int(round(255 * alpha_ov))
            rad = 2 if otype == "paper_scroll" else 10
            draw.rounded_rectangle([x0, y0, x1, y1], radius=rad, fill=(*bg_col, a_bg), outline=(*border_col, a_bg), width=2)
            if otype == "paper_scroll":
                draw.rectangle([x0 + 6, y0 + 6, x1 - 6, y1 - 6], outline=(*border_col, int(a_bg * 0.8)), width=1)
            tx = x0 + pad_x
            ty = y0 + (bh - th_txt) // 2 - bbox[1]
            draw.text((tx, ty), text, fill=(*fg_col, a_fg), font=font)
            if seal_txt:
                sbox = max(24, int(fsize * 0.78))
                sx0 = x1 - pad_x - sbox + 6
                sy0 = cy - sbox // 2
                seal_bg = tuple(ov.get("seal_color", [168, 42, 42]))
                draw.rectangle([sx0, sy0, sx0 + sbox, sy0 + sbox], fill=(*seal_bg, int(235 * alpha_ov)))
                sfont = find_system_font(max(14, int(sbox * 0.68)), "serif", custom_font)
                sb = draw.textbbox((0, 0), seal_txt, font=sfont)
                draw.text(
                    (sx0 + (sbox - (sb[2] - sb[0])) // 2 - sb[0], sy0 + (sbox - (sb[3] - sb[1])) // 2 - sb[1]),
                    seal_txt,
                    fill=(248, 242, 232, a_fg),
                    font=sfont,
                )

        elif otype == "cinema_subtitle":
            text = ov.get("text", "")
            fsize = int(ov.get("font_size", 38))
            font = find_system_font(fsize, ov.get("font_style", "sans"), custom_font)
            bbox = draw.textbbox((0, 0), text, font=font)
            tw_txt, th_txt = bbox[2] - bbox[0], bbox[3] - bbox[1]
            cx = int(round(float(ov.get("x", 0.5)) * w))
            cy = int(round(float(ov.get("y", 0.88)) * h))
            fg_col = tuple(ov.get("text_color", [246, 244, 238]))
            a_fg = int(round(255 * alpha_ov))
            draw.text((cx - tw_txt // 2 + 2, cy - th_txt // 2 + 2), text, fill=(10, 12, 16, int(170 * alpha_ov)), font=font)
            draw.text((cx - tw_txt // 2, cy - th_txt // 2), text, fill=(*fg_col, a_fg), font=font)

        elif otype == "spline_text":
            # Universal animated ribbon/ink stroke + sequential characters flowing along cubic Bezier!
            pts = ov.get("points", [[0.32, 0.72], [0.55, 0.52], [0.72, 0.82], [0.94, 0.55]])
            p0, p1, p2, p3 = [(p[0] * w, p[1] * h) for p in pts]
            draw_dur = float(ov.get("draw_dur", max(0.5, (t1 - t0) * 0.75)))
            prog = apply_ease((t_cur - t0) / max(1e-4, draw_dur), "ease_out")
            stroke_col = tuple(ov.get("stroke_color", [22, 24, 28]))
            text_col = tuple(ov.get("text_color", [238, 212, 138]))
            stroke_w = float(ov.get("stroke_width", 14.0))
            steps = 72
            n_draw = max(2, int(round(steps * prog)))
            curve = [cubic_bezier(p0, p1, p2, p3, k / float(steps)) for k in range(n_draw)]
            for k in range(len(curve) - 1):
                frac = k / max(1.0, steps)
                # Natural calligraphic tapered stroke thickness
                sw_k = max(2, int(round(stroke_w * math.sin(math.pi * frac) ** 0.65)))
                a_k = int(round(215 * alpha_ov * (0.4 + 0.6 * math.sin(math.pi * frac))))
                draw.line([curve[k], curve[k + 1]], fill=(*stroke_col, a_k), width=sw_k)
            # Characters blooming sequentially along spline
            text = ov.get("text", "")
            if text:
                fsize = int(ov.get("font_size", 46))
                font = find_system_font(fsize, "serif", custom_font)
                chars = list(text)
                for idx_c, ch in enumerate(chars):
                    if ch.isspace():
                        continue
                    u_c = (idx_c + 0.5) / max(1.0, len(chars))
                    if u_c > prog:
                        continue
                    c_fade = min(1.0, (prog - u_c) * 6.5)
                    cx_c, cy_c = cubic_bezier(p0, p1, p2, p3, u_c)
                    # Gentle float drift after appearing
                    drift_y = -18.0 * (1.0 - c_fade) + math.sin(t_cur * 2.4 + idx_c) * 4.0
                    a_c = int(round(255 * alpha_ov * c_fade))
                    draw.text((cx_c - fsize * 0.45 + 2, cy_c - fsize * 0.6 + drift_y + 2), ch, fill=(14, 16, 20, int(190 * alpha_ov * c_fade)), font=font)
                    draw.text((cx_c - fsize * 0.45, cy_c - fsize * 0.6 + drift_y), ch, fill=(*text_col, a_c), font=font)

        elif otype == "title_reveal":
            # Staggered vertical OR horizontal museum title reveal + optional subtitle + stamp seal!
            title = ov.get("text", "")
            subtitle = ov.get("subtitle", "")
            orient = ov.get("orientation", "vertical")
            fsize = int(ov.get("font_size", 112))
            font = find_system_font(fsize, ov.get("font_style", "serif"), custom_font)
            sub_font = find_system_font(int(ov.get("subtitle_size", 28)), ov.get("font_style", "serif"), custom_font)
            fg_col = tuple(ov.get("text_color", [244, 238, 224]))
            cx = int(round(float(ov.get("x", 0.30)) * w))
            cy = int(round(float(ov.get("y", 0.36)) * h))
            stagger = float(ov.get("stagger", 0.42))
            chars = list(title)

            if orient == "vertical":
                step_y = int(round(fsize * 1.18))
                top_y = cy - int(round(len(chars) * step_y * 0.5))
                for k, ch in enumerate(chars):
                    ct0 = t0 + k * stagger
                    if t_cur < ct0:
                        continue
                    cu = apply_ease((t_cur - ct0) / 0.55, "ease_out")
                    a_c = int(round(255 * alpha_ov * cu))
                    yy_c = top_y + k * step_y - int(round(14.0 * (1.0 - cu)))
                    bb = draw.textbbox((0, 0), ch, font=font)
                    xx_c = cx - (bb[2] - bb[0]) // 2 - bb[0]
                    draw.text((xx_c + 4, yy_c + 5), ch, fill=(10, 14, 18, int(150 * alpha_ov * cu)), font=font)
                    draw.text((xx_c, yy_c), ch, fill=(*fg_col, a_c), font=font)
                if subtitle and t_cur >= t0 + len(chars) * stagger * 0.7:
                    su = apply_ease((t_cur - (t0 + len(chars) * stagger * 0.7)) / 0.6, "ease_out")
                    a_s = int(round(220 * alpha_ov * su))
                    sx = cx + int(fsize * 0.92)
                    sy0 = top_y + 12
                    for k, ch in enumerate(list(subtitle)):
                        draw.text((sx, sy0 + k * int(sub_font.size * 1.35)), ch, fill=(*fg_col, a_s), font=sub_font)
            else:
                bb_all = draw.textbbox((0, 0), title, font=font)
                start_x = cx - (bb_all[2] - bb_all[0]) // 2
                cur_x = start_x
                for k, ch in enumerate(chars):
                    bb = draw.textbbox((0, 0), ch, font=font)
                    cw_c = bb[2] - bb[0]
                    ct0 = t0 + k * stagger * 0.35
                    if t_cur >= ct0:
                        cu = apply_ease((t_cur - ct0) / 0.45, "ease_out")
                        a_c = int(round(255 * alpha_ov * cu))
                        yy_c = cy - (bb[3] - bb[1]) // 2 - int(round(14.0 * (1.0 - cu)))
                        draw.text((cur_x + 3, yy_c + 4), ch, fill=(10, 14, 18, int(150 * alpha_ov * cu)), font=font)
                        draw.text((cur_x, yy_c), ch, fill=(*fg_col, a_c), font=font)
                    cur_x += cw_c + int(fsize * 0.04)
                if subtitle and t_cur >= t0 + 0.5:
                    su = apply_ease((t_cur - (t0 + 0.5)) / 0.55, "ease_out")
                    sb = draw.textbbox((0, 0), subtitle, font=sub_font)
                    draw.text((cx - (sb[2] - sb[0]) // 2, cy + int(fsize * 0.72)), subtitle, fill=(*fg_col, int(215 * alpha_ov * su)), font=sub_font)

            # Optional stamp seal impact
            seal_txt = ov.get("seal_text", "")
            seal_at = float(ov.get("seal_at", t0 + len(chars) * stagger + 0.35))
            if seal_txt and t_cur >= seal_at:
                su = apply_ease((t_cur - seal_at) / 0.25, "ease_out")
                s_scale = 1.35 - 0.35 * su
                sbox = int(round(int(ov.get("seal_size", 56)) * s_scale))
                sx_c = int(round(float(ov.get("seal_x", (cx + fsize * 0.96) / w)) * w))
                sy_c = int(round(float(ov.get("seal_y", (cy + fsize * 0.32) / h)) * h))
                seal_col = tuple(ov.get("seal_color", [168, 40, 40]))
                a_seal = int(round(230 * alpha_ov * su))
                draw.rectangle([sx_c - sbox // 2, sy_c - sbox // 2, sx_c + sbox // 2, sy_c + sbox // 2], fill=(*seal_col, a_seal))
                sfont = find_system_font(max(16, int(sbox * 0.62)), "serif", custom_font)
                sb = draw.textbbox((0, 0), seal_txt, font=sfont)
                draw.text(
                    (sx_c - (sb[2] - sb[0]) // 2 - sb[0], sy_c - (sb[3] - sb[1]) // 2 - sb[1]),
                    seal_txt,
                    fill=(248, 240, 228, a_seal),
                    font=sfont,
                )

        base_img = Image.alpha_composite(base_img, layer)

    return np.array(base_img.convert("RGB"))


def render_scene_at(scene_state: dict, local_t: float, w: int, h: int, base_dir: Path) -> np.ndarray:
    dur = max(1e-4, scene_state["duration"])
    u = max(0.0, min(1.0, local_t / dur))
    cam = scene_state["camera"]
    eu = apply_ease(u, cam.get("ease", "ease_in_out"))
    z0, z1 = float(cam.get("zoom_start", 1.04)), float(cam.get("zoom_end", 1.14))
    px0, px1 = cam.get("pan_x", [0.0, 0.0])
    py0, py1 = cam.get("pan_y", [0.0, 0.0])
    zoom = z0 + (z1 - z0) * eu
    dx = float(px0) + (float(px1) - float(px0)) * eu
    dy = float(py0) + (float(py1) - float(py0)) * eu

    # Evaluate independent per-layer Stagecraft keyframe tracks!
    layer_xforms = {
        lay.name: evaluate_layer_track(lay.spec, local_t, dur)
        for lay in scene_state["layers"]
    }

    frame = composite_frame(
        scene_state["layers"], w, h,
        cam_dx=dx, cam_dy=dy, cam_zoom=zoom,
        phase_norm=u, t_sec=local_t, periodic=False,
        particles=scene_state.get("particles"),
        layer_transforms=layer_xforms,
    )
    frame = apply_vignette(frame, float(cam.get("vignette", 0.0)))
    frame = draw_overlays(frame, scene_state.get("overlays", []), local_t, base_dir)
    return frame


def main() -> None:
    parser = argparse.ArgumentParser(description="Render Multi-Plane Stagecraft Collage Film (Mode B v2.0).")
    parser.add_argument("collage_json", type=Path, help="Path to collage.json")
    parser.add_argument("--fps", type=int, default=None)
    parser.add_argument("--width", type=int, default=None)
    parser.add_argument("--height", type=int, default=None)
    args = parser.parse_args()

    cfg_path = args.collage_json.resolve()
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    base_dir = cfg_path.parent
    fps = int(args.fps or cfg.get("fps", 60))
    w = int(args.width or cfg.get("width", 1080)) // 2 * 2
    h = int(args.height or cfg.get("height", 1440)) // 2 * 2

    out_path = Path(cfg.get("output", str(base_dir / "output" / "collage_epic.mp4")))
    if not out_path.is_absolute():
        out_path = (base_dir / out_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    scenes = []
    cursor = 0.0
    for idx, sc in enumerate(cfg["scenes"]):
        sdir = Path(sc["dir"])
        if not sdir.is_absolute():
            sdir = (base_dir / sdir).resolve()
        layers = load_scene_layers(sdir, sc, w, h)
        dur = float(sc["duration"])
        tr = sc.get("transition_in") if idx > 0 else None
        overlap = float(tr.get("duration", 0.75)) if tr else 0.0
        start_t = max(0.0, cursor - overlap)
        end_t = start_t + dur
        scenes.append({
            "id": sc.get("id", sdir.name),
            "start": start_t,
            "end": end_t,
            "duration": dur,
            "camera": sc.get("camera", {}),
            "particles": sc.get("particles"),
            "overlays": sc.get("overlays", []),
            "transition_in": tr,
            "overlap": overlap,
            "layers": layers,
        })
        cursor = end_t

    total_dur = cursor
    total_frames = int(round(total_dur * fps))
    global_overlays = cfg.get("global_overlays", [])
    fade_out_sec = float(cfg.get("fade_out_sec", 0.0))
    organic_field = precompute_organic_field(h, w, seed=int(cfg.get("organic_seed", 42)))

    proc = subprocess.Popen(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-s", f"{w}x{h}", "-pix_fmt", "rgb24", "-r", str(fps),
            "-i", "-",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "15",
            "-preset", "medium", "-movflags", "+faststart",
            str(out_path),
        ],
        stdin=subprocess.PIPE,
    )
    assert proc.stdin is not None

    sample_times = set(round(t, 2) for t in np.linspace(0.2, max(0.3, total_dur - 0.25), 12))
    for sc in scenes[1:]:
        sample_times.add(round(sc["start"] + sc["overlap"] * 0.5, 2))
    sample_frames = {min(total_frames - 1, max(0, int(round(t * fps)))) for t in sample_times}
    captured: list[tuple[int, float, np.ndarray]] = []

    print(f"[collage v2] Rendering {len(scenes)} scenes -> {total_dur:.2f}s ({total_frames} frames @ {fps}fps, {w}x{h})", flush=True)
    for i in range(total_frames):
        t = i / float(fps)
        active = [s for s in scenes if s["start"] <= t <= s["end"] + 1e-6] or [scenes[-1]]
        if len(active) == 1:
            frame = render_scene_at(active[0], t - active[0]["start"], w, h, base_dir)
        else:
            sa, sb = active[0], active[1]
            fa = render_scene_at(sa, t - sa["start"], w, h, base_dir)
            fb = render_scene_at(sb, t - sb["start"], w, h, base_dir)
            u = (t - sb["start"]) / max(1e-4, sb["overlap"])
            frame = blend_transition(fa, fb, u, sb["transition_in"] or {}, organic_field)

        if global_overlays:
            frame = draw_overlays(frame, global_overlays, t, base_dir)
        if fade_out_sec > 1e-4 and t > total_dur - fade_out_sec:
            fo = max(0.0, min(1.0, (total_dur - t) / fade_out_sec))
            frame = np.clip(frame.astype(np.float32) * fo, 0, 255).astype(np.uint8)

        proc.stdin.write(frame.tobytes())
        if i in sample_frames:
            captured.append((i, t, frame.copy()))
        if (i + 1) % max(1, fps * 3) == 0 or i == total_frames - 1:
            print(f"[collage v2] progress: {i+1}/{total_frames} ({(i+1)/total_frames*100:.0f}%)", flush=True)

    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg encode failed")

    cols = 4
    rows = math.ceil(len(captured) / cols)
    tw = 270
    th = int(round(tw * h / w))
    pad, hdr = 10, 44
    sheet = Image.new("RGB", (pad + cols * (tw + pad), hdr + rows * (th + 28 + pad)), (22, 24, 28))
    draw = ImageDraw.Draw(sheet)
    f_hdr = find_system_font(17, "mono")
    f_lbl = find_system_font(14, "mono")
    draw.text((14, 12), f"STAGECRAFT QA | {out_path.name} | {total_dur:.1f}s @ {fps}fps ({w}x{h})", fill=(242, 224, 155), font=f_hdr)
    for k, (fidx, tsec, fr) in enumerate(captured):
        r, c = divmod(k, cols)
        x, y = pad + c * (tw + pad), hdr + r * (th + 28 + pad)
        sheet.paste(Image.fromarray(cv2.resize(fr, (tw, th), interpolation=cv2.INTER_AREA)), (x, y))
        draw.text((x + 4, y + th + 4), f"t={tsec:05.2f}s (f{fidx:04d})", fill=(215, 220, 228), font=f_lbl)
    sheet_path = out_path.with_name(f"{out_path.stem}_contact_sheet.jpg")
    sheet.save(sheet_path, quality=92)
    print(f"[collage v2] DONE: {out_path} | QA: {sheet_path}", flush=True)


if __name__ == "__main__":
    main()
