#!/usr/bin/env python3
"""
live-motion v2.0 — Step 3: Clean alpha specks, optional auto-matte fallback for non-RGBA
generators, sub-pixel ECC alignment, median RGB tone matching, and adaptive inspection sheets.

Cross-platform (Windows / macOS / Linux), zero hardcoded author paths.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import platform
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def find_system_font(size: int, style: str = "mono", custom_path: str | None = None) -> ImageFont.ImageFont:
    """Cross-platform font discovery supporting Latin + CJK gracefully."""
    candidates: list[str] = []
    if custom_path:
        candidates.append(custom_path)
    env_font = os.environ.get("LIVE_MOTION_FONT")
    if env_font:
        candidates.append(env_font)

    sys_name = platform.system()
    if sys_name == "Windows":
        win_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        if style == "serif":
            candidates += [str(win_dir / f) for f in ("STSONG.TTF", "simsun.ttc", "msyh.ttc", "georgia.ttf", "times.ttf")]
        elif style == "sans":
            candidates += [str(win_dir / f) for f in ("msyh.ttc", "segoeui.ttf", "arial.ttf")]
        else:
            candidates += [str(win_dir / f) for f in ("consola.ttf", "segoeui.ttf", "arial.ttf")]
    elif sys_name == "Darwin":
        if style == "serif":
            candidates += [
                "/System/Library/Fonts/Songti.ttc",
                "/System/Library/Fonts/Supplemental/Songti.ttc",
                "/System/Library/Fonts/Georgia.ttf",
            ]
        elif style == "sans":
            candidates += [
                "/System/Library/Fonts/PingFang.ttc",
                "/System/Library/Fonts/Helvetica.ttc",
            ]
        else:
            candidates += [
                "/System/Library/Fonts/Menlo.ttc",
                "/System/Library/Fonts/SFNSMono.ttf",
                "/System/Library/Fonts/Helvetica.ttc",
            ]
    else:
        candidates += [
            "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]

    for c in candidates:
        if c and Path(c).exists():
            try:
                return ImageFont.truetype(c, size)
            except Exception:
                continue
    return ImageFont.load_default()


def alpha_over(dst_rgb: np.ndarray, src_rgba: np.ndarray, opacity: float = 1.0, blend: str = "normal") -> np.ndarray:
    a = np.clip((src_rgba[:, :, 3:4] / 255.0) * float(opacity), 0.0, 1.0)
    sc = src_rgba[:, :, :3]
    if blend == "screen":
        blended = 255.0 - ((255.0 - dst_rgb) * (255.0 - sc) / 255.0)
        return dst_rgb * (1.0 - a) + blended * a
    if blend == "add":
        blended = np.clip(dst_rgb + sc, 0.0, 255.0)
        return dst_rgb * (1.0 - a) + blended * a
    if blend == "multiply":
        blended = (dst_rgb * sc) / 255.0
        return dst_rgb * (1.0 - a) + blended * a
    return dst_rgb * (1.0 - a) + sc * a


def clean_alpha_specks(rgba: np.ndarray, thresh: int = 16) -> np.ndarray:
    out = rgba.copy()
    mask_zero = out[:, :, 3] < thresh
    out[mask_zero, 3] = 0
    out[mask_zero, :3] = 0
    return out


def border_auto_matte(rgba: np.ndarray, tol: float = 24.0) -> tuple[np.ndarray, bool]:
    """
    Fallback background removal ONLY when an image backend returns an opaque RGB solid-color
    backdrop (e.g., white / black / chroma green) instead of native 8-bit RGBA.
    Uses border-connected flood fill so opaque interior whites/blacks stay 100% protected.
    """
    h, w = rgba.shape[:2]
    rgb = rgba[:, :, :3].astype(np.float32)
    border = np.concatenate([rgb[0, :], rgb[-1, :], rgb[:, 0], rgb[:, -1]], axis=0)
    bg_color = np.median(border, axis=0)
    border_std = float(np.std(border, axis=0).mean())
    if border_std > 28.0:
        return rgba, False  # Border is not a uniform solid color

    dist = np.linalg.norm(rgb - bg_color[None, None, :], axis=2)
    bg_cand = (dist < tol).astype(np.uint8)
    # Keep only components touching the image border
    num, labels = cv2.connectedComponents(bg_cand, connectivity=4)
    border_labels = set(np.unique(np.concatenate([labels[0, :], labels[-1, :], labels[:, 0], labels[:, -1]])))
    border_labels.discard(0)
    bg_mask = np.isin(labels, list(border_labels))
    if bg_mask.mean() < 0.02:
        return rgba, False

    # Soft anti-aliased edge feathering (1.2px)
    fg = (~bg_mask).astype(np.float32)
    fg_soft = cv2.GaussianBlur(fg, (3, 3), 0.7)
    alpha = np.where(bg_mask, np.clip(fg_soft * 255.0, 0, 255), 255.0)
    out = rgba.copy()
    out[:, :, 3] = np.clip(np.round(alpha), 0, 255).astype(np.uint8)
    out = clean_alpha_specks(out, thresh=16)
    return out, True


def compute_masked_mad(src_rgb: np.ndarray, layer_rgb: np.ndarray, mask: np.ndarray) -> float:
    if mask.sum() < 50:
        return 999.0
    diff = np.abs(src_rgb[mask].astype(np.float32) - layer_rgb[mask].astype(np.float32))
    return float(diff.mean())


def ecc_align_rgba(
    src_rgb: np.ndarray,
    layer_rgba: np.ndarray,
    max_shift_frac: float = 0.03,
    max_scale_dev: float = 0.03,
    max_rot_deg: float = 1.5,
) -> tuple[np.ndarray, dict]:
    h, w = src_rgb.shape[:2]
    alpha = layer_rgba[:, :, 3]
    solid_mask = alpha > 200
    info = {
        "ecc_applied": False,
        "mad_before": round(compute_masked_mad(src_rgb, layer_rgba[:, :, :3], solid_mask), 2),
        "mad_after": None,
        "dx": 0.0,
        "dy": 0.0,
        "rot_deg": 0.0,
        "scale": 1.0,
    }
    if solid_mask.sum() < 400:
        info["mad_after"] = info["mad_before"]
        return layer_rgba, info

    max_ecc = 640
    scale_ds = min(1.0, max_ecc / max(w, h))
    ew, eh = int(round(w * scale_ds)), int(round(h * scale_ds))

    src_gray = cv2.cvtColor(cv2.resize(src_rgb, (ew, eh), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)
    lay_gray = cv2.cvtColor(cv2.resize(layer_rgba[:, :, :3], (ew, eh), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)
    mask_ds = (cv2.resize(solid_mask.astype(np.uint8) * 255, (ew, eh), interpolation=cv2.INTER_NEAREST) > 127).astype(np.uint8)
    mask_eroded = cv2.erode(mask_ds, np.ones((3, 3), np.uint8), iterations=1)
    if mask_eroded.sum() < 200:
        mask_eroded = mask_ds

    warp = np.eye(2, 3, dtype=np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 80, 1e-5)
    try:
        cv2.findTransformECC(src_gray, lay_gray, warp, cv2.MOTION_AFFINE, criteria, inputMask=mask_eroded, gaussFiltSize=5)
    except cv2.error:
        info["mad_after"] = info["mad_before"]
        return layer_rgba, info

    warp_full = warp.copy()
    warp_full[0, 2] /= scale_ds
    warp_full[1, 2] /= scale_ds

    a, b, tx = float(warp_full[0, 0]), float(warp_full[0, 1]), float(warp_full[0, 2])
    c, d, ty = float(warp_full[1, 0]), float(warp_full[1, 1]), float(warp_full[1, 2])
    sx, sy = math.hypot(a, c), math.hypot(b, d)
    rot_deg = math.degrees(math.atan2(c, a))
    cx, cy = w * 0.5, h * 0.5
    dx, dy = (a * cx + b * cy + tx) - cx, (c * cx + d * cy + ty) - cy

    if not (
        abs(dx) <= w * max_shift_frac
        and abs(dy) <= h * max_shift_frac
        and abs(sx - 1.0) <= max_scale_dev
        and abs(sy - 1.0) <= max_scale_dev
        and abs(rot_deg) <= max_rot_deg
    ):
        info["mad_after"] = info["mad_before"]
        return layer_rgba, info

    warped = cv2.warpAffine(
        layer_rgba,
        warp_full,
        (w, h),
        flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0, 0),
    )
    warped = clean_alpha_specks(warped, thresh=16)
    mad_after = compute_masked_mad(src_rgb, warped[:, :, :3], warped[:, :, 3] > 200)
    if mad_after < info["mad_before"] - 0.15:
        info.update({
            "ecc_applied": True,
            "mad_after": round(mad_after, 2),
            "dx": round(dx, 2),
            "dy": round(dy, 2),
            "rot_deg": round(rot_deg, 3),
            "scale": round(0.5 * (sx + sy), 4),
        })
        return warped, info

    info["mad_after"] = info["mad_before"]
    return layer_rgba, info


def tone_match_rgba(src_rgb: np.ndarray, layer_rgba: np.ndarray, gain_lo: float = 0.88, gain_hi: float = 1.12) -> tuple[np.ndarray, list[float]]:
    solid = layer_rgba[:, :, 3] > 220
    if solid.sum() < 400:
        return layer_rgba, [1.0, 1.0, 1.0]
    diff = np.abs(src_rgb.astype(np.float32) - layer_rgba[:, :, :3].astype(np.float32)).mean(axis=2)
    agree = solid & (diff < 42.0)
    if agree.sum() < 300:
        return layer_rgba, [1.0, 1.0, 1.0]

    out = layer_rgba.copy().astype(np.float32)
    gains = []
    for ch in range(3):
        s_med = float(np.median(src_rgb[:, :, ch][agree]))
        l_med = float(np.median(out[:, :, ch][agree]))
        g = float(np.clip(s_med / l_med, gain_lo, gain_hi)) if (l_med > 15.0 and s_med > 15.0) else 1.0
        g = 1.0 + 0.7 * (g - 1.0)
        out[:, :, ch] = np.clip(out[:, :, ch] * g, 0.0, 255.0)
        gains.append(round(g, 4))

    out_u8 = np.clip(np.round(out), 0, 255).astype(np.uint8)
    out_u8[out_u8[:, :, 3] == 0, :3] = 0
    return out_u8, gains


def align_extend_layer(src_rgb: np.ndarray, ext_rgba: np.ndarray) -> tuple[np.ndarray, dict]:
    eh, ew = ext_rgba.shape[:2]
    sh, sw = src_rgb.shape[:2]
    target_h = int(round(sh * 1.10))
    scale = target_h / max(1, eh)
    target_w = max(int(round(ew * scale)), int(round(sw * 1.30)))
    resized = cv2.resize(ext_rgba, (target_w, target_h), interpolation=cv2.INTER_LANCZOS4)
    resized[:, :, 3] = 255
    return resized, {"extend_size": [target_w, target_h], "ecc_applied": False}


def make_checkerboard(w: int, h: int, cell: int = 16, dark: bool = False) -> np.ndarray:
    yy, xx = np.indices((h, w))
    grid = ((xx // cell) + (yy // cell)) % 2
    bg = np.where(grid[:, :, None] == 0, 50, 68).astype(np.uint8) if dark else np.where(grid[:, :, None] == 0, 245, 226).astype(np.uint8)
    return np.repeat(bg, 3, axis=2)


def lighting_deltas(source, composite, checks):
    """Measure luma changes on user-selected receiving surfaces before JPEG encoding."""
    h, w = source.shape[:2]
    results = {}
    for name, (x0, y0, x1, y1) in checks.items():
        if not (0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h):
            raise ValueError(f"Invalid lighting region: {name}")
        before, after = (cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_RGB2GRAY)
                         for img in (source, composite))
        diff = after.astype(np.float32) - before
        results[name] = {"box": checks[name], "mean_luma_delta": round(float(diff.mean()), 2),
                         "mean_abs_luma_delta": round(float(np.abs(diff).mean()), 2)}
    return results


def build_inspection_sheets(
    work_dir: Path,
    src_rgb: np.ndarray | None,
    aligned_layers: list[tuple[dict, np.ndarray]],
    report: dict,
    lighting_checks=None,
) -> tuple[Path | None, Path]:
    font_hdr = find_system_font(22, "mono")
    font_lbl = find_system_font(14, "mono")

    comp_path: Path | None = None
    if src_rgb is not None:
        sh, sw = src_rgb.shape[:2]
        comp = np.full((sh, sw, 3), 240.0, dtype=np.float32)
        for spec, rgba in aligned_layers:
            if spec.get("kind") == "extend":
                eh, ew = rgba.shape[:2]
                x0, y0 = max(0, (ew - sw) // 2), max(0, (eh - sh) // 2)
                crop = rgba[y0 : y0 + sh, x0 : x0 + sw]
                if crop.shape[:2] != (sh, sw):
                    crop = cv2.resize(rgba, (sw, sh), interpolation=cv2.INTER_AREA)
                comp = alpha_over(comp, crop.astype(np.float32), opacity=spec.get("opacity", 1.0), blend=spec.get("blend", "normal"))
            else:
                comp = alpha_over(comp, rgba.astype(np.float32), opacity=spec.get("opacity", 1.0), blend=spec.get("blend", "normal"))
        comp_u8 = np.clip(np.round(comp), 0, 255).astype(np.uint8)
        overall_mad = float(np.abs(src_rgb.astype(np.float32) - comp_u8.astype(np.float32)).mean())
        report["composite_mad"] = round(overall_mad, 2)
        if lighting_checks:
            report["lighting_checks"] = lighting_deltas(src_rgb, comp_u8, lighting_checks)
            print("[align] Inspect lighting regions:", report["lighting_checks"], flush=True)

        hdr_h, gap = 54, 12
        canvas = Image.new("RGB", (sw * 2 + gap, sh + hdr_h), (24, 26, 30))
        canvas.paste(Image.fromarray(src_rgb), (0, hdr_h))
        canvas.paste(Image.fromarray(comp_u8), (sw + gap, hdr_h))
        draw = ImageDraw.Draw(canvas)
        draw.text((16, 14), f"ORIGINAL  ({sw}x{sh})", fill=(240, 242, 245), font=font_hdr)
        draw.text(
            (sw + gap + 16, 14),
            f"RECONSTRUCTED ({len(aligned_layers)} layers)  MAD={overall_mad:.2f}",
            fill=(140, 245, 185) if overall_mad < 18 else (255, 210, 110),
            font=font_hdr,
        )
        comp_path = work_dir / "layers" / "composite.jpg"
        canvas.save(comp_path, quality=93)
    else:
        sh, sw = aligned_layers[0][1].shape[:2]

    # Adaptive light/dark checkerboard Sprite Sheet
    n = len(aligned_layers)
    cols = 4 if n >= 7 else (3 if n >= 5 else max(2, n))
    rows = math.ceil(n / cols)
    tw = 360 if cols >= 4 else 420
    th = int(round(tw * sh / max(1, sw)))
    lbl_h, pad = 34, 14
    sheet = Image.new("RGB", (pad + cols * (tw + pad), 54 + rows * (th + lbl_h + pad)), (246, 245, 241))
    sdraw = ImageDraw.Draw(sheet)
    sdraw.text((pad, 14), f"SPRITE SHEET | {report.get('scene', work_dir.name)} ({n} layers)", fill=(25, 28, 34), font=font_hdr)

    checker_light = make_checkerboard(tw, th, cell=14, dark=False).astype(np.float32)
    checker_dark = make_checkerboard(tw, th, cell=14, dark=True).astype(np.float32)
    for idx, (spec, rgba) in enumerate(aligned_layers):
        r, c = divmod(idx, cols)
        x = pad + c * (tw + pad)
        y = 54 + r * (th + lbl_h + pad)
        thumb_rgba = cv2.resize(rgba, (tw, th), interpolation=cv2.INTER_AREA).astype(np.float32)
        vis_mask = rgba[:, :, 3] >= 16
        use_dark = False
        if vis_mask.sum() > 20:
            mean_vis_luma = float(rgba[:, :, :3][vis_mask].mean())
            max_vis_alpha = int(rgba[:, :, 3][vis_mask].max())
            if mean_vis_luma > 180.0 or max_vis_alpha < 220:
                use_dark = True
        over = alpha_over(checker_dark if use_dark else checker_light, thumb_rgba, 1.0, "normal")
        sheet.paste(Image.fromarray(np.clip(over, 0, 255).astype(np.uint8)), (x, y))
        sdraw.rectangle([x, y, x + tw - 1, y + th - 1], outline=(200, 204, 210), width=1)
        solid_pct = float(vis_mask.mean() * 100.0)
        short_name = spec["name"][:18]
        lbl = f"{short_name} [{spec.get('kind','cutout')} z={spec.get('depth',0.5):.2f} {solid_pct:.1f}%]"
        sdraw.text((x + 4, y + th + 8), lbl, fill=(38, 42, 50), font=font_lbl)

    sheet_path = work_dir / "layers" / "sheet.jpg"
    sheet.save(sheet_path, quality=93)
    return comp_path, sheet_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean, align, tone-match, and inspect RGBA layers.")
    parser.add_argument("work_dir", type=Path, help="Scene working directory containing plan.json")
    parser.add_argument("--plan", type=Path, default=None, help="Optional alternate plan JSON path")
    parser.add_argument("--no-ecc", action="store_true", help="Skip ECC sub-pixel alignment")
    parser.add_argument("--no-tone", action="store_true", help="Skip median RGB tone matching")
    parser.add_argument("--auto-matte", action="store_true", help="Fallback border flood-fill matting if a cutout has no alpha")
    args = parser.parse_args()

    work_dir = args.work_dir.resolve()
    plan_path = args.plan.resolve() if args.plan else (work_dir / "plan.json")
    if not plan_path.exists():
        raise FileNotFoundError(f"Missing {plan_path}")

    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    source_path = work_dir / "source.png"
    src_rgb = np.array(Image.open(source_path).convert("RGB")) if source_path.exists() else None
    sh, sw = (src_rgb.shape[:2]) if src_rgb is not None else (0, 0)

    aligned_dir = work_dir / "layers" / "aligned"
    aligned_dir.mkdir(parents=True, exist_ok=True)

    report = {
        "scene": plan.get("scene", work_dir.name),
        "source_size": [sw, sh] if src_rgb is not None else None,
        "layers": [],
        "warnings": [],
    }

    aligned_layers: list[tuple[dict, np.ndarray]] = []
    for spec in plan["layers"]:
        name = spec["name"]
        kind = spec.get("kind", "cutout")
        raw_rel = spec.get("raw", f"layers/raw/{name}.png")
        raw_path = work_dir / raw_rel
        if not raw_path.exists():
            for ext in (".png", ".jpg", ".jpeg", ".webp"):
                cand = raw_path.with_suffix(ext)
                if cand.exists():
                    raw_path = cand
                    break
            else:
                raise FileNotFoundError(f"Missing raw layer: {raw_path}")

        raw_im = Image.open(raw_path)
        raw_mode, raw_size = raw_im.mode, list(raw_im.size)
        rgba = np.array(raw_im.convert("RGBA"))
        if src_rgb is None and sh == 0:
            sh, sw = rgba.shape[:2]

        layer_info = {"name": name, "kind": kind, "depth": spec.get("depth", 0.5), "raw_mode": raw_mode, "raw_size": raw_size}

        if kind == "extend":
            aligned, ext_info = align_extend_layer(src_rgb if src_rgb is not None else rgba[:, :, :3], rgba)
            layer_info.update(ext_info)
        elif kind == "prop":
            # Independent Stagecraft prop/actor (keep native size or resize if requested; no source ECC lock)
            rgba = clean_alpha_specks(rgba, thresh=16)
            if (rgba[:, :, 3] == 0).mean() < 0.015 and (args.auto_matte or spec.get("auto_matte", False)):
                rgba, matted = border_auto_matte(rgba, tol=float(spec.get("matte_tol", 24.0)))
                layer_info["auto_matted"] = matted
            layer_info["alpha0_pct"] = round(float((rgba[:, :, 3] == 0).mean() * 100.0), 2)
            aligned = rgba
        else:
            if (rgba.shape[1], rgba.shape[0]) != (sw, sh):
                rgba = cv2.resize(rgba, (sw, sh), interpolation=cv2.INTER_LANCZOS4)

            if kind == "cutout" or spec.get("holes", False):
                rgba = clean_alpha_specks(rgba, thresh=16)
                alpha0_pct = float((rgba[:, :, 3] == 0).mean() * 100.0)
                if alpha0_pct < 1.5 and (args.auto_matte or spec.get("auto_matte", False)):
                    rgba, matted = border_auto_matte(rgba, tol=float(spec.get("matte_tol", 24.0)))
                    layer_info["auto_matted"] = matted
                    alpha0_pct = float((rgba[:, :, 3] == 0).mean() * 100.0)
                layer_info["alpha0_pct"] = round(alpha0_pct, 2)
                if alpha0_pct < 1.5:
                    warn = f"{name}: expected transparent {kind} but alpha0_pct={alpha0_pct:.2f}% (opaque!)"
                    report["warnings"].append(warn)
                    print(f"[align] WARNING: {warn}", flush=True)
            else:
                rgba[:, :, 3] = 255
                layer_info["alpha0_pct"] = 0.0

            if src_rgb is not None and not args.no_ecc and not spec.get("skip_ecc", False):
                aligned, ecc_info = ecc_align_rgba(src_rgb, rgba)
                layer_info.update(ecc_info)
            else:
                aligned = rgba
                layer_info["ecc_applied"] = False

            if src_rgb is not None and not args.no_tone and not spec.get("skip_tone", False):
                aligned, gains = tone_match_rgba(src_rgb, aligned)
                layer_info["rgb_gain"] = gains
            else:
                layer_info["rgb_gain"] = [1.0, 1.0, 1.0]

        out_path = aligned_dir / f"{name}.png"
        Image.fromarray(aligned, mode="RGBA").save(out_path, format="PNG")
        layer_info["aligned_path"] = str(out_path)
        report["layers"].append(layer_info)
        aligned_layers.append((spec, aligned))
        print(
            f"[align] {name:20s} kind={kind:6s} raw={raw_mode:4s} "
            f"alpha0={layer_info.get('alpha0_pct', 0):5.1f}% "
            f"ecc={str(layer_info.get('ecc_applied', False)):5s} "
            f"mad={layer_info.get('mad_before', '-')}->{layer_info.get('mad_after', '-')}",
            flush=True,
        )

    comp_path, sheet_path = build_inspection_sheets(work_dir, src_rgb, aligned_layers, report, plan.get("lighting_checks"))
    (work_dir / "layers" / "align_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[align] DONE: composite_mad={report.get('composite_mad', 'n/a')} | {comp_path} | {sheet_path}", flush=True)


if __name__ == "__main__":
    main()
