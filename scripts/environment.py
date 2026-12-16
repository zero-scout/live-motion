"""Source preservation and periodic, scene-independent local motion for Mode A."""
import math

import cv2
import numpy as np


def protect_plate(plate, source, cutouts, region, margin):
    # Keep the generated clean fill under moving silhouettes and their fringes.
    clear = np.ones(plate.shape[:2], np.uint8)
    for layer in cutouts:
        clear[layer[..., 3] > 8] = 0
    distance = cv2.distanceTransform(clear, cv2.DIST_L2, 5)
    weight = region * np.clip((distance - margin) / max(2., margin), 0, 1)
    plate[..., :3] += (source - plate[..., :3]) * weight[..., None]


def gust(phase, wind, delay):
    # Smooth circular pulse, shared by cloth, foliage and hanging objects.
    angle = math.tau * (phase - wind.get("peak", .36) - delay)
    pulse = math.exp((math.cos(angle) - 1) * 3.5)
    return wind.get("idle", .4) + wind.get("strength", .85) * pulse


def ear_flick(phase, motion):
    t = ((phase - motion.get("start", .1)) % 1) / motion.get("duration", .13)
    if t >= 1:
        return 0.
    # Fast pull then a smaller, slower rebound. Zero velocity at both ends.
    return math.sin(math.pi * t / .42)**2 if t < .42 else -.24 * math.sin(math.pi * (t-.42)/.58)**2


def ripples(image, phase, motion, mask):
    """A falling streak meets its own expanding wave on a perspective ground plane."""
    h, w = image.shape[:2]
    left, top, right, bottom = motion["box"]
    life = float(motion.get("life", .19))
    if not 0 < life <= .94:
        raise ValueError("ripples life must be in (0, .94]")
    rng = np.random.default_rng(motion.get("seed", 42))
    events = rng.random((motion.get("count", 48), 5)).tolist()
    out = image.copy()
    for x, y, start, size, tilt in events:
        age = (phase-start) % 1
        if life < age < .94:
            continue
        cx, cy = int(w*(left+x*(right-left))), int(h*(top+y*(bottom-top)))
        radius = w * motion.get("radius", .042) * (.46+.54*y) * (.68+.55*size)
        ratio = .14+.16*y
        reach = int(radius+6)
        x0, x1 = max(0,cx-reach), min(w,cx+reach+1)
        y0, y1 = max(0,cy-int(.11*h)), min(h,cy+int(radius*ratio+6))
        if x0 >= x1 or y0 >= y1:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1].astype('f')
        dx, dy = xx-cx, yy-cy
        if age > life:
            f = (1-age)/.06
            line = np.exp(-((dx+dy*.21)/.86)**2 - ((dy+.085*h*f)/(.009*h))**2)
            light = line * 58 * math.sin(math.pi*f)
        else:
            t = age/life
            d = np.sqrt(dx**2+((dy+(.08*tilt-.04)*dx)/ratio)**2)
            r = radius * (1-(1-t)**1.6)
            u = (d-r)/max(1.6, w*.003)
            fade = min(1., t*12) * (1-t)**1.4
            wave = np.exp(-u*u) - .65*np.exp(-(u+1.6)**2)
            light = (36 + 19*np.sin(dx*.24+tilt*6)) * wave * fade
            sample = cv2.remap(image, xx, yy+wave*fade*3, cv2.INTER_LINEAR,
                               borderMode=cv2.BORDER_REPLICATE)
            light = light[..., None] + sample[..., :3] - image[y0:y1,x0:x1,:3]
        if light.ndim == 2:
            light = light[..., None]
        out[y0:y1,x0:x1,:3] += light * mask[y0:y1,x0:x1,None]
    return out
