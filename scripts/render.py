#!/usr/bin/env python3
"""
live-motion v4 — Mode A periodic layered animation.

See references/local-actions.md for optional layer effects and fixed-camera QA.
Measure the loop seam both before encoding and after decoding the exported MP4.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from align import find_system_font
from eyelids import blink_amount, blink_image, eye_regions, gaze_image
from environment import protect_plate, gust, ear_flick, ripples
from zero_v4 import ZeroV4
from motion_photo import decoded_seam, export_photo

TAU = 2.0 * math.pi


def alpha_over_canvas(dst: np.ndarray, src: np.ndarray, opacity: float = 1.0, blend: str = "normal") -> np.ndarray:
    a = np.clip((src[:, :, 3:4] / 255.0) * float(opacity), 0.0, 1.0)
    sc = src[:, :, :3]
    if blend == "screen":
        blended = 255.0 - ((255.0 - dst) * (255.0 - sc) / 255.0)
        return dst * (1.0 - a) + blended * a
    if blend == "add":
        blended = np.clip(dst + sc, 0.0, 255.0)
        return dst * (1.0 - a) + blended * a
    if blend == "multiply":
        blended = (dst * sc) / 255.0
        return dst * (1.0 - a) + blended * a
    return dst * (1.0 - a) + sc * a


def make_box_mask(h: int, w: int, box: list[float] | None, feather: float = 0.04) -> np.ndarray | None:
    if not box:
        return None
    x0, y0, x1, y1 = [float(v) for v in box]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = xx / max(1.0, w - 1)
    ny = yy / max(1.0, h - 1)
    f = max(1e-4, feather)
    mx = np.clip((nx - x0) / f, 0.0, 1.0) * np.clip((x1 - nx) / f, 0.0, 1.0)
    my = np.clip((ny - y0) / f, 0.0, 1.0) * np.clip((y1 - ny) / f, 0.0, 1.0)
    return (mx * my).astype(np.float32)


def precompute_boil_fields(h: int, w: int, steps: int, amp: float, scale: float, seed: int) -> list[tuple[np.ndarray, np.ndarray]]:
    rng = np.random.default_rng(seed)
    gh = max(8, int(round(h / max(4.0, scale))))
    gw = max(8, int(round(w / max(4.0, scale))))
    fields = []
    for _ in range(max(2, steps)):
        dx_s = rng.normal(0.0, 1.0, (gh, gw)).astype(np.float32)
        dy_s = rng.normal(0.0, 1.0, (gh, gw)).astype(np.float32)
        dx = cv2.GaussianBlur(cv2.resize(dx_s, (w, h), interpolation=cv2.INTER_CUBIC), (0, 0), sigmaX=max(2.0, scale * 0.25))
        dy = cv2.GaussianBlur(cv2.resize(dy_s, (w, h), interpolation=cv2.INTER_CUBIC), (0, 0), sigmaX=max(2.0, scale * 0.25))
        fields.append(((dx / (float(dx.std()) + 1e-6)) * amp, (dy / (float(dy.std()) + 1e-6)) * amp))
    return fields


def expand_splits(motions: list[dict]) -> list[dict]:
    """Expand compact `splits` definitions into individual staggered box-masked motions."""
    expanded: list[dict] = []
    for m in motions:
        if m.get("type") == "splits":
            base_motion = m.get("motion", {})
            boxes = m.get("boxes", [])
            phase_step = float(m.get("phase_step", 1.1))
            for k, box in enumerate(boxes):
                item = dict(base_motion)
                item["box"] = box
                item["phase"] = float(base_motion.get("phase", 0.0)) + k * phase_step
                expanded.append(item)
        else:
            expanded.append(m)
    return expanded


class LayerAsset:
    def __init__(self, spec: dict, rgba: np.ndarray, canvas_w: int, canvas_h: int):
        self.name = spec["name"]
        self.kind = spec.get("kind", "cutout")
        self.depth = float(spec.get("depth", 0.5))
        self.opacity = float(spec.get("opacity", 1.0))
        self.blend = spec.get("blend", "normal")
        self.motions = expand_splits(spec.get("motions", []))
        self.spec = spec
        self.eyes = {}
        self.wind = {}

        if self.kind == "extend":
            eh, ew = rgba.shape[:2]
            scale = max(canvas_h * 1.14 / max(1, eh), canvas_w * 1.30 / max(1, ew))
            self.rgba = cv2.resize(rgba, (int(round(ew * scale)), int(round(eh * scale))), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
        elif self.kind == "prop":
            # Keep natural proportions scaled cleanly relative to canvas width if `fit_width` given
            if "fit_width" in spec:
                tw = max(4, int(round(canvas_w * float(spec["fit_width"]))))
                th = max(4, int(round(rgba.shape[0] * (tw / max(1, rgba.shape[1])))))
                self.rgba = cv2.resize(rgba, (tw, th), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
            elif (rgba.shape[1], rgba.shape[0]) != (canvas_w, canvas_h) and spec.get("match_canvas", True):
                self.rgba = cv2.resize(rgba, (canvas_w, canvas_h), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
            else:
                self.rgba = rgba.astype(np.float32)
        else:
            if (rgba.shape[1], rgba.shape[0]) != (canvas_w, canvas_h):
                self.rgba = cv2.resize(rgba, (canvas_w, canvas_h), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
            else:
                self.rgba = rgba.astype(np.float32)

        self.h, self.w = self.rgba.shape[:2]
        self.base_x, self.base_y = np.meshgrid(
            np.arange(self.w, dtype=np.float32),
            np.arange(self.h, dtype=np.float32),
        )
        # Precompute mirrored seamless tile for `extend_scroll` if used
        self.tile_x: np.ndarray | None = None
        if any(m.get("type") == "extend_scroll" for m in self.motions):
            mirrored = np.ascontiguousarray(self.rgba[:, ::-1, :])
            self.tile_x = np.concatenate([self.rgba, mirrored], axis=1)

        self.boil_cache: dict[int, list[tuple[np.ndarray, np.ndarray]]] = {}
        self.box_cache: dict[int, np.ndarray | None] = {}
        for idx, m in enumerate(self.motions):
            action = m.get("type")
            if action in ("light_pool", "ripples", "ear_flick") and not m.get("box"):
                raise ValueError(f"{self.name}: {action} requires a normalized box")
            if action == "ear_flick" and ("pivot" not in m or not 0 < m.get("duration", .13) < 1):
                raise ValueError(f"{self.name}: ear_flick requires a pivot and duration in (0, 1)")
            self.box_cache[idx] = make_box_mask(self.h, self.w, m.get("box"), feather=float(m.get("feather", 0.04)))
            if m.get("type") == "line_boil":
                self.boil_cache[idx] = precompute_boil_fields(
                    self.h, self.w,
                    int(m.get("steps", 14)),
                    float(m.get("amp", 1.8)),
                    float(m.get("scale", 24.0)),
                    int(m.get("seed", 101 + idx * 37)),
                )

    def render_local(self, phase_norm: float, t_sec: float, periodic: bool = True) -> tuple[np.ndarray, float]:
        img = self.rgba
        opacity_mul = self.opacity
        bright_mul = 1.0
        map_x: np.ndarray | None = None
        map_y: np.ndarray | None = None

        def ensure_maps():
            nonlocal map_x, map_y
            if map_x is None:
                map_x = self.base_x.copy()
                map_y = self.base_y.copy()

        theta = TAU * phase_norm
        dx_rigid, dy_rigid = 0.0, 0.0
        rot_deg_total = 0.0
        rot_pivot = (0.5, 0.5)
        scale_x, scale_y = 1.0, 1.0
        scale_pivot = (0.5, 0.5)
        sheen_specs: list[dict] = []
        flow_specs: list[tuple[int, dict]] = []
        wrap_border = False

        # First handle seamless `extend_scroll` (continuous scrolling window / sky backdrop!)
        for m in self.motions:
            if m.get("type") == "extend_scroll" and self.tile_x is not None:
                tw2 = self.tile_x.shape[1]  # 2 * self.w
                direction = float(m.get("direction", -1.0))  # -1 = scene moves left (vehicle going right)
                if periodic:
                    cycles = int(m.get("cycles", 1))
                    offset = (direction * cycles * tw2 * phase_norm) % tw2
                else:
                    speed_px = float(m.get("speed_px", 260.0))
                    offset = (direction * speed_px * t_sec) % tw2
                ix = int(math.floor(offset))
                frac = offset - ix
                x_idx0 = (np.arange(self.w) + ix) % tw2
                x_idx1 = (x_idx0 + 1) % tw2
                img = self.tile_x[:, x_idx0, :] * (1.0 - frac) + self.tile_x[:, x_idx1, :] * frac

        for idx, m in enumerate(self.motions):
            mtype = m.get("type", "")
            ph = float(m.get("phase", 0.0))
            box_mask = self.box_cache[idx]

            wind = gust(phase_norm, self.wind, m["wind_delay"]) if self.wind and "wind_delay" in m else 1.
            if mtype == "ripples":
                img = ripples(img, phase_norm, m, box_mask)
            elif mtype == "light_pool":
                img = img.copy()
                strength = m.get("amp", .1) * math.sin(theta * int(m.get("freq", 1)) + ph)
                img[..., :3] *= 1 + strength * box_mask[..., None]
            elif mtype == "gaze":
                img = gaze_image(img, self.eyes[idx], phase_norm, m)
            elif mtype == "blink":
                img = blink_image(img, self.eyes[idx], blink_amount(phase_norm, m))
            elif mtype == "float":
                fx, fy = int(m.get("fx", 1)), int(m.get("fy", 1))
                ax, ay = float(m.get("ax", 0.0)), float(m.get("ay", 6.0))
                hz = float(m.get("hz", 0.4))
                ang_x = (fx * theta if periodic else TAU * fx * t_sec * hz) + ph
                ang_y = (fy * theta if periodic else TAU * fy * t_sec * hz) + ph
                ox, oy = ax * math.sin(ang_x), ay * math.sin(ang_y)
                if box_mask is not None:
                    ensure_maps()
                    map_x -= ox * box_mask
                    map_y -= oy * box_mask
                else:
                    dx_rigid += ox
                    dy_rigid += oy

            elif mtype in ("sway", "cloth_ripple"):
                freq = int(m.get("freq", 2 if mtype == "cloth_ripple" else 1))
                amp = wind * float(m.get("amp", 14.0 if mtype == "cloth_ripple" else 8.0))
                waves = float(m.get("waves", 2.2 if mtype == "cloth_ripple" else 1.15))
                anchor = m.get("anchor", "top")
                hz = float(m.get("hz", 0.9 if mtype == "cloth_ripple" else 0.5))
                ang = (freq * theta if periodic else TAU * freq * t_sec * hz) + ph
                ensure_maps()

                if anchor in ("top", "bottom"):
                    u = self.base_y / max(1.0, self.h - 1)
                    if m.get("box"):
                        y0, y1 = float(m["box"][1]), float(m["box"][3])
                        u = np.clip(((u - y0) if anchor == "top" else (y1 - u)) / max(1e-4, y1 - y0), 0.0, 1.0)
                    elif anchor == "bottom":
                        u = 1.0 - u
                    if mtype == "cloth_ripple":
                        # Dual-harmonic traveling cloth wave + subtle perpendicular billow
                        w1 = np.sin(ang - waves * TAU * u)
                        w2 = 0.42 * np.sin(2.0 * ang - waves * 1.7 * TAU * u + 0.9)
                        disp_x = amp * (u ** 1.15) * (w1 + w2)
                        disp_y = 0.25 * amp * (u ** 1.2) * np.cos(ang - waves * TAU * u)
                        mask = box_mask if box_mask is not None else 1.0
                        map_x -= disp_x * mask
                        map_y -= disp_y * mask
                    else:
                        disp = amp * (u ** 1.3) * np.sin(ang - waves * TAU * u)
                        map_x -= disp * (box_mask if box_mask is not None else 1.0)
                else:
                    u = self.base_x / max(1.0, self.w - 1)
                    if m.get("box"):
                        x0, x1 = float(m["box"][0]), float(m["box"][2])
                        u = np.clip(((u - x0) if anchor == "left" else (x1 - u)) / max(1e-4, x1 - x0), 0.0, 1.0)
                    elif anchor == "right":
                        u = 1.0 - u
                    if mtype == "cloth_ripple":
                        w1 = np.sin(ang - waves * TAU * u)
                        w2 = 0.42 * np.sin(2.0 * ang - waves * 1.7 * TAU * u + 0.9)
                        disp_y = amp * (u ** 1.15) * (w1 + w2)
                        disp_x = 0.25 * amp * (u ** 1.2) * np.cos(ang - waves * TAU * u)
                        mask = box_mask if box_mask is not None else 1.0
                        map_y -= disp_y * mask
                        map_x -= disp_x * mask
                    else:
                        disp = amp * (u ** 1.3) * np.sin(ang - waves * TAU * u)
                        map_y -= disp * (box_mask if box_mask is not None else 1.0)

            elif mtype in ("rock", "pendulum_sway", "ear_flick"):
                freq = int(m.get("freq", 1))
                deg = float(m.get("deg", 3.5 if mtype == "pendulum_sway" else 1.8))
                hz = float(m.get("hz", 0.55))
                ang = (freq * theta if periodic else TAU * freq * t_sec * hz) + ph
                swing = wind * deg * (math.sin(ang) + (0.22 * math.sin(2.0 * ang + 0.6) if mtype == "pendulum_sway" else 0.0))
                if mtype == "ear_flick":
                    swing = deg * ear_flick(phase_norm, m)
                    if not swing:
                        continue
                if box_mask is not None and m.get("box"):
                    # Local pivot rotation inside a box (e.g. individual hanging sign on a shared layer!)
                    bx0, by0, bx1, by1 = [float(v) for v in m["box"]]
                    px = float(m["pivot"][0]) * self.w if "pivot" in m else (0.5 * (bx0 + bx1) * self.w)
                    py = float(m["pivot"][1]) * self.h if "pivot" in m else (by0 * self.h)
                    rad = math.radians(-swing)
                    ca, sa = math.cos(rad), math.sin(rad)
                    rx = self.base_x - px
                    ry = self.base_y - py
                    ensure_maps()
                    map_x += ((ca * rx - sa * ry + px) - self.base_x) * box_mask
                    map_y += ((sa * rx + ca * ry + py) - self.base_y) * box_mask
                else:
                    rot_deg_total += swing
                    if "pivot" in m:
                        rot_pivot = (float(m["pivot"][0]), float(m["pivot"][1]))

            elif mtype == "breathe":
                freq = int(m.get("freq", 1))
                sc = float(m.get("scale", 0.018))
                axis = m.get("axis", "both")
                ang = (freq * theta if periodic else TAU * freq * t_sec * float(m.get("hz", 0.45))) + ph
                s = 1.0 + sc * math.sin(ang)
                if axis in ("both", "x"):
                    scale_x *= s
                if axis in ("both", "y"):
                    scale_y *= s
                if "pivot" in m:
                    scale_pivot = (float(m["pivot"][0]), float(m["pivot"][1]))

            elif mtype in ("bounce", "jolt_bounce"):
                freq = int(m.get("freq", 4 if mtype == "jolt_bounce" else 2))
                ay = float(m.get("ay", 5.5 if mtype == "jolt_bounce" else 7.0))
                ax = float(m.get("ax", 1.5 if mtype == "jolt_bounce" else 0.0))
                sq = float(m.get("squash", 0.014))
                hz = float(m.get("hz", 1.4 if mtype == "jolt_bounce" else 0.65))
                ang = (freq * theta if periodic else TAU * freq * t_sec * hz) + ph
                if mtype == "jolt_bounce":
                    # Realistic rhythmic train/mechanical jolt (multi-harmonic integer pulse)
                    jolt = math.sin(ang) + 0.45 * math.sin(2.0 * ang + 0.7) + 0.25 * math.sin(3.0 * ang + 1.9)
                    ox, oy = ax * math.sin(ang + 0.5), ay * (jolt / 1.55)
                else:
                    v = math.sin(ang)
                    ox, oy = 0.0, -ay * abs(v)
                    scale_y *= 1.0 + sq * v
                    scale_x *= 1.0 - sq * 0.5 * v
                if box_mask is not None:
                    ensure_maps()
                    map_x -= ox * box_mask
                    map_y -= oy * box_mask
                else:
                    dx_rigid += ox
                    dy_rigid += oy
                if "pivot" in m:
                    scale_pivot = (float(m["pivot"][0]), float(m["pivot"][1]))

            elif mtype == "flicker":
                freq = int(m.get("freq", 2))
                amp = float(m.get("amp", 0.16))
                mode = m.get("mode", "alpha")
                ang = (freq * theta if periodic else TAU * freq * t_sec * float(m.get("hz", 0.8))) + ph
                val = 1.0 + amp * math.sin(ang)
                if mode == "bright":
                    bright_mul *= val
                else:
                    opacity_mul *= max(0.0, min(1.0, val))

            elif mtype == "line_boil":
                fields = self.boil_cache[idx]
                steps = len(fields)
                if periodic:
                    step_idx = int(math.floor(((phase_norm + 0.5 / steps) % 1.0) * steps)) % steps
                else:
                    step_idx = int(math.floor(t_sec * float(m.get("fps", 7.5)))) % steps
                bx, by = fields[step_idx]
                ensure_maps()
                mask = box_mask if box_mask is not None else 1.0
                map_x += bx * mask
                map_y += by * mask

            elif mtype == "sheen":
                sheen_specs.append(m)

            elif mtype in ("flow_scroll", "drift_wrap"):
                flow_specs.append((idx, m))

            elif mtype == "pan_continuous":
                if periodic:
                    dx_rigid += float(m.get("ax", 22.0)) * math.sin(theta + ph)
                    dy_rigid += float(m.get("ay", 0.0)) * math.sin(theta + ph)
                else:
                    dx_rigid += float(m.get("vx", 28.0)) * t_sec
                    dy_rigid += float(m.get("vy", 0.0)) * t_sec

        # Apply rigid affine transform
        if abs(dx_rigid) > 1e-4 or abs(dy_rigid) > 1e-4 or abs(rot_deg_total) > 1e-4 or abs(scale_x - 1.0) > 1e-4 or abs(scale_y - 1.0) > 1e-4:
            px = (rot_pivot[0] if abs(rot_deg_total) > 1e-4 else scale_pivot[0]) * self.w
            py = (rot_pivot[1] if abs(rot_deg_total) > 1e-4 else scale_pivot[1]) * self.h
            rad = math.radians(rot_deg_total)
            ca, sa = math.cos(rad), math.sin(rad)
            M = np.array([
                [ca * scale_x, -sa * scale_y, px - ca * scale_x * px + sa * scale_y * py + dx_rigid],
                [sa * scale_x,  ca * scale_y, py - sa * scale_x * px - ca * scale_y * py + dy_rigid],
            ], dtype=np.float32)
            img = cv2.warpAffine(
                img, M, (self.w, self.h), flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REPLICATE if self.kind in ("plate", "extend") else cv2.BORDER_CONSTANT,
                borderValue=(0, 0, 0, 0),
            )

        # Apply seamless dual-phase `flow_scroll` (waterfalls, roads, steam, rivers — zero edge tear!)
        for idx, m in flow_specs:
            box_mask = self.box_cache[idx]
            if m.get("type") == "drift_wrap":
                sx = float(m.get("dx_tiles", 0)) * self.w * phase_norm if periodic else float(m.get("vx", 0.0)) * t_sec
                sy = float(m.get("dy_tiles", 1)) * self.h * phase_norm if periodic else float(m.get("vy", 120.0)) * t_sec
                ensure_maps()
                map_x = np.mod(map_x - sx, self.w - 1.001)
                map_y = np.mod(map_y - sy, self.h - 1.001)
                wrap_border = True
            else:
                # Dual half-phase cross-faded advection (industry shader technique for waterfalls/steam/roads!)
                angle_rad = math.radians(float(m.get("angle_deg", 90.0)))  # 90=down, -90=up, 0=right
                dist_px = float(m.get("dist_px", 55.0))
                cycles = int(m.get("cycles", 1))
                p1 = ((phase_norm * cycles) if periodic else (t_sec * float(m.get("hz", 0.7)))) % 1.0
                p2 = (p1 + 0.5) % 1.0
                # Smooth triangle crossfade weights (exact sum = 1.0, exact periodic wrap!)
                w1 = 1.0 - abs(2.0 * p1 - 1.0)
                w2 = 1.0 - w1
                vx, vy = math.cos(angle_rad) * dist_px, math.sin(angle_rad) * dist_px
                mx1 = (self.base_x - vx * (p1 - 0.5)).astype(np.float32)
                my1 = (self.base_y - vy * (p1 - 0.5)).astype(np.float32)
                mx2 = (self.base_x - vx * (p2 - 0.5)).astype(np.float32)
                my2 = (self.base_y - vy * (p2 - 0.5)).astype(np.float32)
                bmode = cv2.BORDER_REPLICATE if self.kind in ("plate", "extend") else cv2.BORDER_CONSTANT
                im1 = cv2.remap(img, mx1, my1, cv2.INTER_LINEAR, borderMode=bmode, borderValue=(0, 0, 0, 0))
                im2 = cv2.remap(img, mx2, my2, cv2.INTER_LINEAR, borderMode=bmode, borderValue=(0, 0, 0, 0))
                flowed = im1 * w1 + im2 * w2
                if box_mask is not None:
                    img = img * (1.0 - box_mask[:, :, None]) + flowed * box_mask[:, :, None]
                else:
                    img = flowed

        if map_x is not None and map_y is not None:
            bmode = cv2.BORDER_WRAP if wrap_border else (
                cv2.BORDER_REPLICATE if self.kind in ("plate", "extend") else cv2.BORDER_CONSTANT
            )
            img = cv2.remap(img, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=bmode, borderValue=(0, 0, 0, 0))

        if abs(bright_mul - 1.0) > 1e-3:
            img = img.copy()
            img[:, :, :3] = np.clip(img[:, :, :3] * bright_mul, 0.0, 255.0)

        for m in sheen_specs:
            freq = int(m.get("freq", 1))
            alpha_s = float(m.get("alpha", 0.22))
            width_s = float(m.get("width", 0.16))
            ang_deg = float(m.get("angle_deg", 28.0))
            pos = ((phase_norm * freq) if periodic else (t_sec * float(m.get("hz", 0.45)))) % 1.0
            rad = math.radians(ang_deg)
            u_max = abs(math.cos(rad)) + abs(math.sin(rad))
            pad_s = max(0.35, 3.5 * width_s)
            sweep = -pad_s + (u_max + 2.0 * pad_s) * pos
            env = math.sin(math.pi * pos) ** 0.5
            u = (self.base_x / self.w) * math.cos(rad) + (self.base_y / self.h) * math.sin(rad)
            band = np.exp(-0.5 * ((u - sweep) / max(0.02, width_s)) ** 2) * alpha_s * env
            img = img.copy()
            img[:, :, :3] = np.clip(img[:, :, :3] + band[:, :, None] * 255.0 * (img[:, :, 3:4] / 255.0), 0.0, 255.0)

        return img, opacity_mul


def render_particles(canvas: np.ndarray, spec: dict | None, phase_norm: float, t_sec: float, periodic: bool = True) -> np.ndarray:
    if not spec:
        return canvas
    h, w = canvas.shape[:2]
    kind = spec.get("kind", "gold_dust")
    count = int(spec.get("count", 55))
    seed = int(spec.get("seed", 777))
    opacity = float(spec.get("opacity", 0.72))
    rng = np.random.default_rng(seed)

    xs0 = rng.uniform(0.0, w, count)
    ys0 = rng.uniform(0.0, h, count)
    depths = rng.uniform(0.55, 1.45, count)
    sizes = rng.uniform(1.5, 4.2, count) * depths
    phases = rng.uniform(0.0, TAU, count)

    overlay = np.zeros((h, w, 3), dtype=np.float32)
    alpha_buf = np.zeros((h, w), dtype=np.float32)

    for i in range(count):
        if kind == "rain":
            cycles_y = int(round(depths[i] * 2.0))
            if periodic:
                px = (xs0[i] - 1.0 * w * phase_norm) % w
                py = (ys0[i] + cycles_y * h * phase_norm) % h
            else:
                px = (xs0[i] - 240.0 * depths[i] * t_sec) % w
                py = (ys0[i] + 1050.0 * depths[i] * t_sec) % h
            length = 24.0 * depths[i]
            x1, y1 = int(round(px)), int(round(py))
            x2, y2 = int(round(px - length * 0.22)), int(round(py + length))
            cv2.line(overlay, (x1, y1), (x2, y2), (220, 232, 248), max(1, int(round(depths[i]))), cv2.LINE_AA)
            cv2.line(alpha_buf, (x1, y1), (x2, y2), 0.38 * opacity * depths[i], max(1, int(round(depths[i]))), cv2.LINE_AA)
        elif kind in ("gold_dust", "embers", "snow"):
            if periodic:
                px = (xs0[i] + (0.0 if kind == "snow" else 1.0 * w * phase_norm) + 22.0 * math.sin(TAU * phase_norm + phases[i])) % w
                py = (ys0[i] + (1.0 if kind == "snow" else -1.0) * h * phase_norm) % h
            else:
                px = (xs0[i] + (18.0 if kind == "snow" else 75.0) * depths[i] * t_sec + 20.0 * math.sin(2.0 * t_sec + phases[i])) % w
                py = (ys0[i] + (95.0 if kind == "snow" else -85.0) * depths[i] * t_sec) % h
            twinkle = 0.55 + 0.45 * math.sin((TAU * 2 * phase_norm if periodic else 3.5 * t_sec) + phases[i])
            r = max(1, int(round(sizes[i])))
            col = (245, 248, 255) if kind == "snow" else ((232, 198, 120) if kind == "gold_dust" else (255, 168, 72))
            cv2.circle(overlay, (int(px), int(py)), r, col, -1, cv2.LINE_AA)
            cv2.circle(alpha_buf, (int(px), int(py)), r + 1, 0.70 * opacity * twinkle, -1, cv2.LINE_AA)
        elif kind == "bubbles":
            px = (xs0[i] + 16.0 * math.sin((TAU * phase_norm if periodic else 2.4 * t_sec) + phases[i])) % w
            py = (ys0[i] - (1.0 * h * phase_norm if periodic else 110.0 * depths[i] * t_sec)) % h
            r = max(2, int(round(sizes[i] * 1.4)))
            cv2.circle(overlay, (int(px), int(py)), r, (215, 248, 255), 1, cv2.LINE_AA)
            cv2.circle(alpha_buf, (int(px), int(py)), r, 0.55 * opacity, 1, cv2.LINE_AA)
        elif kind in ("leaves", "petals"):
            if periodic:
                px = (xs0[i] + 1.0 * w * phase_norm + 24.0 * math.sin(TAU * phase_norm + phases[i])) % w
                py = (ys0[i] + 1.0 * h * phase_norm) % h
            else:
                px = (xs0[i] + 68.0 * depths[i] * t_sec) % w
                py = (ys0[i] + 125.0 * depths[i] * t_sec) % h
            r = max(3, int(round(sizes[i] * 1.6)))
            ang = math.degrees(phases[i] + (TAU * phase_norm if periodic else t_sec * 2.2))
            col = (248, 198, 212) if kind == "petals" else (238, 178, 62)
            cv2.ellipse(overlay, (int(px), int(py)), (r, max(2, r // 2)), ang, 0, 360, col, -1, cv2.LINE_AA)
            cv2.ellipse(alpha_buf, (int(px), int(py)), (r, max(2, r // 2)), ang, 0, 360, 0.72 * opacity, -1, cv2.LINE_AA)

    alpha_buf = np.clip(alpha_buf, 0.0, 1.0)[:, :, None]
    return np.clip(canvas * (1.0 - alpha_buf) + overlay * alpha_buf, 0.0, 255.0)


def composite_frame(
    layers: list[LayerAsset],
    w: int,
    h: int,
    cam_dx: float,
    cam_dy: float,
    cam_zoom: float,
    phase_norm: float,
    t_sec: float,
    periodic: bool = True,
    particles: dict | None = None,
    layer_transforms: dict[str, dict] | None = None,
    local_preview: np.ndarray | None = None,
    camera: ZeroV4 | None = None,
) -> np.ndarray:
    canvas = np.zeros((h, w, 3), dtype=np.float32)
    cx, cy = w * 0.5, h * 0.5

    for lay in layers:
        xform = (layer_transforms or {}).get(lay.name)
        if xform is not None and xform.get("opacity", 1.0) <= 1e-4:
            continue

        l_img, op = lay.render_local(phase_norm, t_sec, periodic=periodic)
        if xform is not None:
            op *= float(xform.get("opacity", 1.0))
        if op <= 1e-4:
            continue

        lh, lw = l_img.shape[:2]
        if local_preview is not None:
            ph, pw = local_preview.shape[:2]
            neutral = np.float32([[pw/w, 0, (w-lw)*pw/(2*w)], [0, ph/h, (h-lh)*ph/(2*h)]])
            thumb = cv2.warpAffine(l_img, neutral, (pw, ph), flags=cv2.INTER_LINEAR)
            local_preview[:] = alpha_over_canvas(local_preview, thumb, op, lay.blend)
        if camera is not None:
            # Premultiply for sampling so transparent pixels cannot darken the edges.
            src = l_img.copy()
            src[:, :, :3] *= src[:, :, 3:4] / 255.
            warped = cv2.warpPerspective(src, camera.matrix(lay, phase_norm), (w, h),
                                         flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
            warped[:, :, :3] *= 255. / np.maximum(warped[:, :, 3:4], 1e-5)
            canvas = alpha_over_canvas(canvas, warped, opacity=op, blend=lay.blend)
            continue
        # Depth-weighted camera parallax & dolly zoom
        layer_zoom = 1.0 + (cam_zoom - 1.0) * (0.40 + 0.60 * max(0.0, lay.depth))
        tx = -cam_dx * lay.depth
        ty = -cam_dy * lay.depth
        l_scale = 1.0
        l_rot = 0.0
        if xform is not None:
            tx += float(xform.get("x", 0.0))
            ty += float(xform.get("y", 0.0))
            l_scale = float(xform.get("scale", 1.0))
            l_rot = float(xform.get("rot", 0.0))
            if xform.get("flip_x", False):
                l_img = np.ascontiguousarray(l_img[:, ::-1, :])

        total_s = layer_zoom * l_scale
        lcx, lcy = lw * 0.5, lh * 0.5
        rad = math.radians(l_rot)
        ca, sa = math.cos(rad) * total_s, math.sin(rad) * total_s
        M = np.array([
            [ca, -sa, cx - (ca * lcx - sa * lcy) + tx],
            [sa,  ca, cy - (sa * lcx + ca * lcy) + ty],
        ], dtype=np.float32)

        bmode = cv2.BORDER_REPLICATE if lay.kind in ("plate", "extend") else cv2.BORDER_CONSTANT
        warped = cv2.warpAffine(l_img, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=bmode, borderValue=(0, 0, 0, 0))
        canvas = alpha_over_canvas(canvas, warped, opacity=op, blend=lay.blend)

    if particles:
        canvas = render_particles(canvas, particles, phase_norm, t_sec, periodic=periodic)

    return np.clip(np.round(canvas), 0, 255).astype(np.uint8)


def compute_auto_zoom(layers: list[LayerAsset], w: int, h: int, ax: float, ay: float, dolly: float) -> float:
    max_d = max((abs(l.depth) for l in layers if l.kind not in ("extend", "prop")), default=1.0)
    margin_x = abs(ax) * max(1.0, max_d) + 10.0
    margin_y = abs(ay) * max(1.0, max_d) + 10.0
    return max(1.035, (w + 2.0 * margin_x) / w, (h + 2.0 * margin_y) / h) + abs(dolly)


def load_scene_layers(work_dir: Path, motion_cfg: dict, w: int, h: int) -> list[LayerAsset]:
    plan_path = work_dir / "plan.json"
    plan_map = {}
    if plan_path.exists():
        for item in json.loads(plan_path.read_text(encoding="utf-8")).get("layers", []):
            plan_map[item["name"]] = item

    aligned_dir = work_dir / "layers" / "aligned"
    layer_cfgs = motion_cfg.get("layers", [])
    if not layer_cfgs and plan_map:
        layer_cfgs = list(plan_map.values())

    assets: list[LayerAsset] = []
    for lcfg in layer_cfgs:
        name = lcfg["name"]
        merged = dict(plan_map.get(name, {}))
        merged.update(lcfg)
        # Allow direct file path override (`file`) for Mode B stagecraft prop libraries
        if "file" in merged:
            p = Path(merged["file"])
            if not p.is_absolute():
                p = (work_dir / p).resolve()
        else:
            p = aligned_dir / f"{name}.png"
        if not p.exists():
            raise FileNotFoundError(f"Aligned layer missing: {p} (run align.py first)")
        rgba = np.array(Image.open(p).convert("RGBA"))
        asset = LayerAsset(merged, rgba, w, h)
        asset.wind = motion_cfg.get("wind", {})
        for idx, motion in enumerate(asset.motions):
            if motion.get("type") in ("blink", "gaze"):
                with Image.open(aligned_dir / (motion["mask"] + ".png")) as mask:
                    asset.eyes[idx] = eye_regions(np.asarray(mask), asset.w, asset.h)
        assets.append(asset)
    for asset in assets:
        lock = asset.spec.get("source_lock")
        if lock:
            if asset.kind != "plate":
                raise ValueError("source_lock requires a full-size plate")
            with Image.open(work_dir / "source.png") as src:
                source = np.asarray(src.convert("RGB").resize((w,h), Image.Resampling.LANCZOS))
            region = make_box_mask(h, w, lock["box"], lock.get("feather", .04))
            protect_plate(asset.rgba, source, (a.rgba for a in assets if a.kind == "cutout"),
                          region, lock.get("margin", 4))
    return assets


def main() -> None:
    parser = argparse.ArgumentParser(description="Render 60fps seamless 2.5D Live Loop (Mode A).")
    parser.add_argument("work_dir", type=Path, help="Scene working directory containing layers/aligned & motion.json")
    parser.add_argument("--motion", type=Path, default=None, help="Optional custom motion.json path")
    parser.add_argument("--fps", type=int, default=None)
    parser.add_argument("--width", type=int, default=None)
    parser.add_argument("--height", type=int, default=None)
    parser.add_argument("--output-dir", type=Path, help="Separate export directory for review renders")
    parser.add_argument("--motion-photo", action="store_true", help="Also export Android Motion Photo JPEG and transfer ZIP")
    args = parser.parse_args()

    work_dir = args.work_dir.resolve()
    motion_path = args.motion.resolve() if args.motion else (work_dir / "motion.json")
    if not motion_path.exists():
        raise FileNotFoundError(f"Missing {motion_path}")

    cfg = json.loads(motion_path.read_text(encoding="utf-8"))
    fps = int(args.fps or cfg.get("fps", 60))
    duration = float(cfg.get("duration", 2.0))
    n_frames = max(2, int(round(fps * duration)))
    w = int(args.width or cfg.get("width", 1080)) // 2 * 2
    h = int(args.height or cfg.get("height", 1440)) // 2 * 2

    layers = load_scene_layers(work_dir, cfg, w, h)
    cam = cfg.get("camera", {})
    ax, ay = float(cam.get("ax", 14.0)), float(cam.get("ay", 4.5))
    fx, fy = int(cam.get("fx", 1)), int(cam.get("fy", 2))
    dolly, dolly_freq = float(cam.get("dolly", 0.015)), int(cam.get("dolly_freq", 1))
    zoom_cfg = cam.get("zoom", "auto")
    base_zoom = compute_auto_zoom(layers, w, h, ax, ay, dolly) if zoom_cfg == "auto" else float(zoom_cfg)
    camera = ZeroV4(layers, w, h, cam, n_frames) if cam.get("preset") == "zero-v4" else None
    if camera:
        base_zoom = camera.zoom
    particles = cfg.get("particles")

    out_dir = args.output_dir.resolve() if args.output_dir else work_dir / "output"
    def draw(phase, t_sec, local):
        theta = TAU * phase
        cam_dx = ax * math.sin(fx * theta)
        cam_dy = ay * math.sin(fy * theta)
        cam_zoom = base_zoom + dolly * math.sin(dolly_freq * theta)

        local.fill(0)
        return composite_frame(layers, w, h, cam_dx, cam_dy, cam_zoom, phase, t_sec,
                                periodic=True, particles=particles, local_preview=local, camera=camera)

    _export(work_dir, out_dir, w, h, fps, duration, n_frames, cfg, draw, camera, base_zoom, args.motion_photo)


def export_custom(work_dir, draw_bgr, *, duration=2.5, fps=60, motion_photo=False):
    """Encode a scene-specific OpenCV callback on a periodic [0,1) clock."""
    work_dir = Path(work_dir).resolve()
    frames = round(duration * fps)
    if fps <= 0 or frames < 3:
        raise ValueError("Expected positive fps and at least three frames")
    first = draw_bgr(0.)
    if not isinstance(first, np.ndarray) or first.dtype != np.uint8 or first.ndim != 3 or first.shape[2] != 3:
        raise ValueError("draw_bgr must return H x W x 3 uint8 BGR")
    h, w = first.shape[:2]
    if w % 2 or h % 2 or not h or not w:
        raise ValueError("Use positive even dimensions for H.264")

    def draw(phase, t_sec, local):
        img = first if phase == 0 else draw_bgr(phase)
        if not isinstance(img, np.ndarray) or img.shape != first.shape or img.dtype != np.uint8:
            raise ValueError(f"Frame shape or type changed at phase {phase:.5f}")
        return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    return _export(work_dir, work_dir / "output", w, h, fps, frames / fps, frames,
                   {"all_intra": True}, draw, None, None, motion_photo)


def _export(work_dir, out_dir, w, h, fps, duration, n_frames, cfg, draw, camera, base_zoom, motion_photo=False):
    out_dir.mkdir(parents=True, exist_ok=True)
    mp4_path = out_dir / "live_loop.mp4"
    mp4_3x_path = out_dir / "live_loop_3x.mp4"

    proc = subprocess.Popen(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-s", f"{w}x{h}", "-pix_fmt", "rgb24", "-r", str(fps),
            "-i", "-",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            *(["-qp", "16", "-preset", "fast", "-threads", "5"] if base_zoom is None else [
                "-crf", str(cfg.get("crf", 16 if camera else 15)),
                *(["-preset", "fast", "-tune", "grain"] if camera or "crf" in cfg else ["-preset", "medium"]),
            ]),
            *(["-g", "1"] if cfg.get("all_intra", camera is not None) else []),
            "-movflags", "+faststart",
            str(mp4_path),
        ],
        stdin=subprocess.PIPE,
    )
    assert proc.stdin is not None

    first_frame = None
    prev_frame = None
    step_diffs = []
    acc_motion = np.zeros((h, w), dtype=np.float32)
    local = np.zeros((max(1, round(216*h/w)), 216, 3), np.float32)
    local_changes = np.zeros(local.shape[:2], np.float32)
    previous_local = None
    sample_indices = {0, n_frames // 4, n_frames // 2, (3 * n_frames) // 4, n_frames - 1}
    samples: dict[int, np.ndarray] = {}

    try:
        for i in range(n_frames):
            frame = draw(i / n_frames, i / fps, local)
            if base_zoom is not None:
                if previous_local is not None:
                    local_changes += np.abs(local-previous_local).mean(axis=2)
                previous_local = local.copy()
            proc.stdin.write(frame.tobytes())

            if i == 0:
                first_frame = frame.copy()
            if prev_frame is not None:
                diff_map = np.abs(frame.astype(np.float32) - prev_frame.astype(np.float32)).mean(axis=2)
                step_diffs.append(float(diff_map.mean()))
                acc_motion += diff_map
            prev_frame = frame.copy()
            if i in sample_indices:
                samples[i] = frame.copy()

    finally:
        proc.stdin.close()
        proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("ffmpeg encode failed")

    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "2", "-i", str(mp4_path), "-c", "copy", "-movflags", "+faststart", str(mp4_3x_path)],
        check=True,
    )

    assert first_frame is not None and prev_frame is not None
    seam_diff = float(np.abs(prev_frame.astype(np.float32) - first_frame.astype(np.float32)).mean())
    med_step = float(np.median(step_diffs)) if step_diffs else 1e-6
    local_ref = 0.5 * (step_diffs[0] + step_diffs[-1]) if len(step_diffs) >= 2 else med_step
    lsr = seam_diff / max(med_step, 1e-6)
    lscr = seam_diff / max(local_ref, 1e-6)
    decoded = decoded_seam(mp4_path, n_frames)
    passed = 0.80 <= lscr <= 1.20 and decoded["pass"]

    # Motion Vitality Audit (detect timid "barely moving" renders!)
    mean_map = acc_motion / max(1, len(step_diffs))
    p95_motion = float(np.percentile(mean_map, 95))
    p99_motion = float(np.percentile(mean_map, 99))
    vitality = "VIVID" if p99_motion >= 7.0 else ("MODERATE" if p99_motion >= 3.5 else "TIMID_WARNING")

    if base_zoom is not None:
        local_mean = local_changes / max(1, len(step_diffs))
        local_p99 = float(np.percentile(local_mean, 99))
        heat = np.clip(local_mean * 210 / max(1., local_p99), 0, 255).astype("uint8")
        cv2.imwrite(str(out_dir / "local_motion.png"), cv2.applyColorMap(heat, cv2.COLORMAP_INFERNO))
    audit = {
        "scene": work_dir.name,
        "fps": fps,
        "duration_sec": duration,
        "frames": n_frames,
        "size": [w, h],
        "base_zoom": round(base_zoom, 4) if base_zoom is not None else None,
        **({"camera": camera.audit()} if camera else {}),
        "seam_diff": round(seam_diff, 4),
        "local_neighbor_diff": round(local_ref, 4),
        "median_step_diff": round(med_step, 4),
        "local_seam_ratio": round(lscr, 4),
        "loop_seam_ratio": round(lsr, 4),
        "motion_p95": round(p95_motion, 2),
        "motion_p99": round(p99_motion, 2),
        "fixed_camera_p99_at_216w": round(local_p99, 4) if base_zoom is not None else None,
        "motion_vitality": vitality,
        "decoded": decoded,
        "pass": passed,
        "mp4": str(mp4_path),
        "mp4_3x": str(mp4_3x_path),
    }
    (out_dir / "loop_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")

    # Export 5-frame verification strip + motion heatmap thumbnail!
    ordered = sorted(samples.keys())
    tw = 240
    th = int(round(tw * h / w))
    pad, hdr = 10, 44
    strip = Image.new("RGB", (pad + (len(ordered) + 1) * (tw + pad), hdr + th + 28), (24, 26, 30))
    draw = ImageDraw.Draw(strip)
    f_hdr = find_system_font(17, "mono")
    f_lbl = find_system_font(14, "mono")
    status_col = (120, 245, 175) if passed else (255, 130, 120)
    draw.text(
        (14, 12),
        f"LIVE LOOP QA | raw {lscr:.3f} / MP4 {decoded['local_seam_ratio']:.3f} ({'PASS' if passed else 'CHECK'}) | Motion p99={p99_motion:.1f} ({vitality})",
        fill=status_col,
        font=f_hdr,
    )
    for k, idx in enumerate(ordered):
        x = pad + k * (tw + pad)
        strip.paste(Image.fromarray(cv2.resize(samples[idx], (tw, th), interpolation=cv2.INTER_AREA)), (x, hdr))
        draw.text((x + 4, hdr + th + 5), f"f{idx:03d} t={idx/fps:.2f}s", fill=(215, 220, 228), font=f_lbl)
    # 6th tile: Motion Heatmap showing exactly where the motion lives!
    norm = np.clip(mean_map / (p99_motion + 1e-5) * 255.0, 0, 255).astype(np.uint8)
    heat = cv2.cvtColor(cv2.applyColorMap(norm, cv2.COLORMAP_INFERNO), cv2.COLOR_BGR2RGB)
    hx = pad + len(ordered) * (tw + pad)
    strip.paste(Image.fromarray(cv2.resize(heat, (tw, th), interpolation=cv2.INTER_AREA)), (hx, hdr))
    draw.text((hx + 4, hdr + th + 5), f"HEATMAP p99={p99_motion:.1f}", fill=(255, 210, 120), font=f_lbl)

    strip_path = out_dir / "loop_verify_strip.jpg"
    strip.save(strip_path, quality=92)
    print(f"[render] {mp4_path} | raw={lscr:.3f} MP4={decoded['local_seam_ratio']:.3f} ({'PASS' if passed else 'CHECK'}) | vitality={vitality} (p99={p99_motion:.1f})", flush=True)
    if motion_photo:
        if not passed:
            raise RuntimeError("Loop seam failed. Fix the source before exporting a Motion Photo.")
        audit["motion_photo"] = export_photo(mp4_path, out_dir)
        (out_dir / "loop_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    return audit


if __name__ == "__main__":
    main()
