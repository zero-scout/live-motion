"""Off-axis camera for a periodic multilayer shot. All maps are output to source."""
from math import cos, sin, radians, tau
import numpy as np


def inverse_map(w, h, lw, lh, phase, depth, zoom, strength):
    t = tau * (phase % 1)
    a = t - 1.19
    s = strength * min(w / 864, h / 1152)
    dx = s * 39 * sin(a)
    dy = s * (13 * sin(2*a + .31) + 3 * sin(a))
    f = 940 * max(w / 864, h / 1152)
    pitch = radians(-.44 * cos(t - .17)) * s * 940 / f
    k = 1 / (zoom + .004 * strength * cos(t - .35))
    # Keep the eye aimed at the subject while travelling across the other planes.
    ax = -(w-1)*k/2 - dx + s*(5*sin(a+.36) + 4)
    ay = -(h-1)*k/2 - dy
    offset = np.array([[k, 0, ax], [0, k, ay], [0, 0, 1]])
    tilt = np.array([[1, 0, 0], [0, cos(pitch), -f*sin(pitch)],
                     [0, sin(pitch)/f, cos(pitch)]])
    plane = np.array([[1, 0, (lw-1)/2 + depth*dx],
                      [0, 1, (lh-1)/2 + depth*dy], [0, 0, 1]])
    return plane @ tilt @ offset


class ZeroV4:
    def __init__(self, layers, w, h, cfg, frames):
        self.w, self.h = w, h
        self.focus = cfg.get("focus")
        by_name = {l.name: l for l in layers}
        if self.focus not in by_name or len(by_name) != len(layers):
            raise ValueError("zero-v4 requires unique layer names and camera.focus naming the subject")
        hero = by_name[self.focus]
        values = {l.name: l.depth - hero.depth for l in layers}
        far, near = -min(values.values()), max(values.values())
        if not all(np.isfinite(d) for d in values.values()) or max(far, near) <= 0:
            raise ValueError("zero-v4 needs distinct finite layer depths")
        # Normalize each side separately. Never magnify tiny differences within a group.
        self.depths = {n: 1 + d * (.79/max(.79, far) if d < 0 else 1.1/max(1.1, near))
                       for n, d in values.items()}
        self.strength = float(cfg.get("strength", 1))
        if not 0 < self.strength <= 1:
            raise ValueError("zero-v4 strength must be in (0, 1]")
        # Reduce camera travel if a close crop would cut through the focus layer.
        if hero.kind == "cutout":
            mask = hero.rgba[:, :, 3] > 32
            extent = max(mask.any(axis=0).mean(), mask.any(axis=1).mean())
            self.strength *= min(1., max(.35, (1. - extent) / .24))
        self.zoom = self.fit(layers, frames)

    def matrix(self, layer, phase):
        return inverse_map(self.w, self.h, layer.w, layer.h, phase,
                           self.depths[layer.name], self.zoom, self.strength)

    def fit(self, layers, frames):
        # Find one constant crop for the entire loop. Constrain only painted edges.
        w, h = self.w, self.h
        corners = np.array([[0, w-1, 0, w-1], [0, 0, h-1, h-1], [1]*4])
        zoom = 1.043
        for layer in layers:
            alpha = layer.rgba[:, :, 3]
            edges = (alpha[:, :2], alpha[:, -2:], alpha[:2], alpha[-2:])
            left, right, top, bottom = (e.max() > 16 for e in edges)
            if not any((left, right, top, bottom)):
                continue
            for i in range(frames):
                while True:
                    p = inverse_map(w, h, layer.w, layer.h, i/frames,
                                    self.depths[layer.name], zoom, self.strength) @ corners
                    x, y = p[:2] / p[2]
                    if not ((left and x.min() < 1) or (right and x.max() > layer.w-2)
                            or (top and y.min() < 1) or (bottom and y.max() > layer.h-2)):
                        break
                    zoom += .002
                    if zoom > 1.23:
                        raise ValueError(f"{layer.name}: extend the painted edges or lower camera.strength")
        return zoom

    def audit(self):
        return dict(preset="zero-v4", focus=self.focus, strength=round(self.strength, 4),
                    effective_depths={n: round(d, 4) for n, d in self.depths.items()})
