"""Periodic eyelid occlusion for a front or three-quarter face with a visible eye mask."""
import cv2
import numpy as np


def blink_amount(phase, motion):
    # Durations are fractions of a loop. Wrapping the time keeps events at phase zero valid.
    close = float(motion.get("close", .055))
    hold = float(motion.get("hold", .025))
    reopen = float(motion.get("open", .105))
    if min(close, reopen) <= 0 or hold < 0 or close + hold + reopen > 1:
        raise ValueError("blink needs positive close/open, nonnegative hold, and total <= 1")
    t = (phase - float(motion.get("start", .42))) % 1.
    u = max(0., min(t / close, 1., (close + hold + reopen - t) / reopen))
    return u*u*(3.-2.*u)


def eye_regions(mask, w, h):
    """Two largest separate alpha islands. Trace upper and lower lashes per image column."""
    if mask.ndim != 3 or mask.shape[2] != 4:
        raise ValueError("blink needs an RGBA matte with a separate opaque shape for each visible eye")
    alpha = cv2.resize(mask[:, :, 3], (w, h))
    _, ids, stats, _ = cv2.connectedComponentsWithStats((alpha > 118).astype('uint8'))
    result = []
    for label in (1 + np.argsort(-stats[1:, 4]))[:2]:
        left, top, width, height, area = map(int, stats[label])
        if area < max(40, .00035*w*h):
            continue
        if width > .55*w or height > .6*h or width < 10 or height < 6:
            raise ValueError("blink mask should cover the visible eyes only")
        m = ids[top:top+height, left:left+width] == label
        upper = np.argmax(m, axis=0).astype('f')
        lower = height-1-np.argmax(m[::-1], axis=0).astype('f')
        def smooth(line):
            return cv2.GaussianBlur(line[None], (0, 1), max(.85, width*.018))
        upper, lower = smooth(upper), smooth(lower)
        feather = max(1., height*.018)
        pad = min(int(height*.12), left, top, w-left-width, h-top-height)
        upper, lower = (np.pad(a, ((0,0),(pad,pad)), mode="edge")+pad for a in (upper, lower))
        mid = cv2.GaussianBlur(upper + .61 * (lower-upper), (0, 1), max(1., width*.06))
        m = np.pad(m, pad)
        yy, xx = np.mgrid[:m.shape[0], :m.shape[1]].astype('f')
        # Soften the transition into surrounding fur without leaking the iris.
        distance = cv2.distanceTransform((~m).astype('uint8'), cv2.DIST_L2, 5)
        inner = np.exp(-.5*(distance/(2.1*feather))**2)
        result.append((left-pad, top-pad, xx, yy, upper, lower, mid, inner, feather))
    if not result:
        raise ValueError("No eye-sized components in blink mask")
    return result


def gaze_image(image, regions, phase, motion):
    # Move the interior of each eye while pinning the eyelid contour.
    amount = blink_amount(phase, dict(start=motion.get("start", .16),
                                     close=motion.get("move", .05),
                                     hold=motion.get("hold", .27),
                                     open=motion.get("return", .08)))
    if not amount:
        return image
    out = image.copy()
    for x, y, xx, yy, upper, lower, mid, mask, feather in regions:
        h, w = yy.shape
        dist = cv2.distanceTransform((mask == 1).astype('uint8'), cv2.DIST_L2, 5)
        # Pin the taper at the tear ducts even when included in a broad mask.
        _, radius, _, (cx, cy) = cv2.minMaxLoc(dist)
        radial = np.hypot(xx-cx, yy-cy) / max(radius, 1.)
        weight = np.clip(np.minimum((dist-.078*h)/(.18*h), (1.-radial)/.48), 0, 1)
        weight *= (3 - 2*weight)*weight*amount
        sx = xx+x-weight*motion.get("dx", .055)*w
        sy = yy+y-weight*motion.get("dy", -.02)*h
        moved = cv2.remap(image, sx, sy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        out[y:y+h,x:x+w,:3] = moved[..., :3]
    return out


def blink_image(image, regions, amount):
    if amount <= 0:
        return image
    out = image.copy()
    for x, y, xx, yy, upper, lower, mid, mask, feather in regions:
        # Pull texture from adjacent fur over the eye, keeping the iris fixed until occluded.
        h, w = yy.shape
        hi = upper + amount * (mid-upper)
        lo = lower + amount * (mid-lower)
        edge = np.where(yy <= mid, hi-yy, yy-lo)
        sample_y = y + np.where(yy <= mid, upper-4*feather, lower+4*feather)
        sample_y = sample_y + np.where(yy <= mid, yy-hi, yy-lo)*.62
        skin = cv2.remap(image, xx+x, sample_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        target = out[y:y+h, x:x+w, :3]
        lid = np.clip(.5+edge/(2*feather), 0, 1) * mask * min(1., amount*8)
        shade = .95-.33*np.exp(-(edge/(6*feather))**2)
        lash = np.exp(-(edge/(1.45*feather))**2) * mask**3 * min(1., amount*8)
        color = target*(1-lid[...,None]) + skin[:,:,:3]*(shade*lid)[...,None]
        lash *= np.where(yy <= mid, .65, .33+.32*amount)
        target[:] = color*(1-lash[...,None])
    return out
