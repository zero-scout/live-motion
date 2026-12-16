#!/usr/bin/env python3
"""
live-motion v2.0 — Step 1: Prepare source image for layer extraction.

Center-crops any user image (photo, illustration, sketch, painting, collage) to the
nearest native image-generation aspect ratio (1:1, 2:3, 3:2, 3:4, 4:3, 9:16, 16:9)
so extracted layers never suffer geometric stretching. Cross-platform & zero-config.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from PIL import Image, ImageOps

NATIVE_RATIOS = [
    ("1:1", 1, 1),
    ("2:3", 2, 3),
    ("3:2", 3, 2),
    ("3:4", 3, 4),
    ("4:3", 4, 3),
    ("9:16", 9, 16),
    ("16:9", 16, 9),
]


def pick_ratio(w: int, h: int, force_ratio: str | None = None) -> tuple[str, int, int]:
    if force_ratio:
        for label, rw, rh in NATIVE_RATIOS:
            if label == force_ratio:
                return label, rw, rh
        raise ValueError(f"Unsupported ratio '{force_ratio}'. Allowed: {[r[0] for r in NATIVE_RATIOS]}")
    src = w / max(1, h)
    return min(NATIVE_RATIOS, key=lambda r: abs((r[1] / r[2]) - src))


def center_crop_to_ratio(img: Image.Image, rw: int, rh: int) -> Image.Image:
    w, h = img.size
    target = rw / rh
    cur = w / max(1, h)
    if abs(cur - target) < 1e-4:
        return img
    if cur > target:
        new_w = int(round(h * target))
        left = (w - new_w) // 2
        return img.crop((left, 0, left + new_w, h))
    new_h = int(round(w / target))
    top = (h - new_h) // 2
    return img.crop((0, top, w, top + new_h))


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare source image for live-motion layer extraction.")
    parser.add_argument("input_image", type=Path, help="Path to input image (jpg/png/webp/bmp)")
    parser.add_argument("work_dir", type=Path, help="Scene working directory (created automatically)")
    parser.add_argument("--ratio", type=str, default=None, help="Force specific ratio (e.g. 3:4, 9:16, 16:9, 1:1)")
    parser.add_argument("--max-dim", type=int, default=1440, help="Downscale longest edge if larger (default 1440)")
    args = parser.parse_args()

    work_dir = args.work_dir.resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "layers" / "raw").mkdir(parents=True, exist_ok=True)
    (work_dir / "layers" / "aligned").mkdir(parents=True, exist_ok=True)
    (work_dir / "output").mkdir(parents=True, exist_ok=True)

    img = ImageOps.exif_transpose(Image.open(args.input_image)).convert("RGB")
    orig_w, orig_h = img.size

    label, rw, rh = pick_ratio(orig_w, orig_h, args.ratio)
    cropped = center_crop_to_ratio(img, rw, rh)

    cw, ch = cropped.size
    if max(cw, ch) > args.max_dim:
        scale = args.max_dim / max(cw, ch)
        new_w = max(2, int(round(cw * scale)) // 2 * 2)
        new_h = max(2, int(round(ch * scale)) // 2 * 2)
        cropped = cropped.resize((new_w, new_h), Image.Resampling.LANCZOS)
    else:
        new_w = cw // 2 * 2
        new_h = ch // 2 * 2
        if (new_w, new_h) != (cw, ch):
            cropped = cropped.crop((0, 0, new_w, new_h))

    source_png = work_dir / "source.png"
    cropped.save(source_png, format="PNG")

    meta = {
        "input_path": str(args.input_image.resolve()),
        "orig_size": [orig_w, orig_h],
        "aspect_ratio": label,
        "ratio_wh": [rw, rh],
        "source_size": [cropped.size[0], cropped.size[1]],
        "source_png": str(source_png.resolve()),
    }
    (work_dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[prepare] OK: {source_png} ({cropped.size[0]}x{cropped.size[1]}, ratio={label})", flush=True)


if __name__ == "__main__":
    main()
