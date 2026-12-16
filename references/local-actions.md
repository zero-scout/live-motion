# Local actions for Mode A

Use a fresh output folder during review. The optional controls below use normalized xy boxes in the aligned layer coordinate system and loop fractions for timing. Only the original oscillator field `phase` uses radians. Use the full example configs in this package as syntax references. The two example scenes require their own original source and aligned layers.

## Preserve existing reflected light

Put `"source_lock":{"box":[-0.06,0.585,1.06,1.06],"feather":0.05,"margin":3}` on a full-size plate. This restores visible source.png colors inside the soft box, leaving a buffer around the union of the active cutouts. Margin is in render pixels. To keep the feather outside an edge, extend the box beyond it. Compare a still reconstruction with the source at full size before animation.

Use this for fixed paving, walls and contact details. Check that every removed object in the selected region has a matching registered cutout. Missing cutouts, large excursions, translucent layers and previously painted rain can leave stationary copies. For a moving reflection request a separate layer and clean plate.

## Rain and warm light

On an unobstructed patch of wet ground, add these entries to the plate motions.

```json
[
  {"type":"ripples","box":[0.02,0.70,1,1],"seed":22,"count":64,"life":0.21,"radius":0.05,"feather":0.025},
  {"type":"light_pool","box":[0.4,0.65,0.88,1],"freq":2,"amp":0.13,"phase":0,"feather":0.145}
]
```

Each ripple has a short incoming streak, a perspective ring and local refraction. Count is hits per loop, radius is a fraction of layer width, and life must be greater than zero and at most 0.94. Keep rain particles for atmospheric streaks separate. Match light_pool freq and phase to a visible lamp's bright flicker. This is localized exposure modulation. It preserves the color of the photographed reflection.

## A shared gust

At the top level add `"wind":{"peak":0.33,"idle":0.39,"strength":0.88}`. The gain varies from near idle to idle plus strength. Add `"wind_delay":0` on the branch, 0.052 inside the curtain splits motion, 0.07 on a steam sway, and 0.135 on a pendulum. Choose the order from the visible direction of travel. Applies only to sway, cloth_ripple, rock and pendulum_sway. Set the fabric anchor and the pendulum attachment point first. Wind modulates amplitudes. It does not determine hinge direction or move the whole scene.

## Attention and blink

On an intact open-eyed head use gaze before blink. Point both at the same registered RGBA mask. Omit the mask from visible layers.

```json
[
  {"type":"gaze","mask":"eyes","start":0.164,"move":0.052,"hold":0.296,"return":0.049,"dx":-0.065,"dy":-0.028},
  {"type":"blink","mask":"eyes","start":0.487,"close":0.05,"hold":0.014,"open":0.081}
]
```

Gaze offsets are fractions of each padded eye region. Use small offsets, with positive x to the right and positive y down. A blink can conceal the return. Each event's durations must fit in one loop. For the ears, on their own cutout, use `{"type":"ear_flick","box":[0.58,0,0.96,0.36],"pivot":[0.71,0.22],"start":0.105,"duration":0.138,"deg":8,"feather":0.05}`. Use a short positive duration below 1. Stagger the second ear with a smaller angle. Check the ear base, tear ducts and eyelid in motion. If fur sampling looks unnatural, use supplied eyelid poses or skip the blink.

## Review

Use `python scripts/render.py <scene> --motion <config.json> --output-dir <review>` from the skill folder. Check the MP4, loop_audit.json and local_motion.png. The latter visualizes the mean absolute RGB step change from a parallel 216-pixel-wide composite before camera and global particles. It includes local brightness effects. Each map is normalized individually. The field fixed_camera_p99_at_216w summarizes this preview. It cannot certify physical realism. Check the action in the decoded video and keep the raw and decoded seam tests separate from subjective review. A motion warning is diagnostic, especially on a still portrait. Test with `python -m unittest discover -s tests -v`.
