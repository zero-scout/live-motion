# Layer Planning & Multi-Backend RGBA Extraction Guide (`v2.0`)

## 1. Plan layers around the movement in this shot

Choose the main action before writing plan.json. Use the relevant items below. A stable frame can carry a moving view, a changing line or a mechanical action.

1. **Atmosphere & Sky**: Separate static sky/horizon (`plate`) from drifting clouds, mist, celestial bodies (sun/moon), or aurora (`cutout`).
2. **Portals / Windows / Windshields / Mirrors**: If ANY window, train frame, arch, or reflection shows a separate moving world → MUST use an `extend` layer (wider `4:3` / `16:9` continuous exterior) behind a `plate` with transparent `holes: true`!
3. **Flexible & Hanging Physics**: Flags, banners, curtains, capes, scarves, long hair, hanging lanterns, dangling shop signs, foliage fronds → MUST be isolated `cutout`s (or addressed with multi-box `splits`) so they receive vivid `cloth_ripple` or `pendulum_sway`.
4. **Flowing Media & Mechanical Cycles**: Waterfalls, rivers, waves, roads, steam/smoke, neon glow, spinning wheels, sewing needles, rain/snow → isolate so `flow_scroll`, `flicker`, or `jolt_bounce` drives continuous unmistakable motion.
5. **Hero Subject & Vehicles**: People, animals, bikes, boats, cars, birds → separate cleanly from the `plate` (which must seamlessly inpaint the area behind them so parallax reveals never create double-vision ghosting!).
6. **Optional foreground**. Separate existing grass, leaves or branches when their movement helps convey depth. Keep a stationary window frame or machine anchored. Do not introduce an extra foreground layer just to create parallax.

---

## 2. Layer Kinds (`plan.json`)

| `kind` | Depth | Alpha Rule | Role |
| :--- | :---: | :--- | :--- |
| **`extend`** | `-1.5 .. -0.8` | Opaque (wider `4:3` / `16:9`) | Exterior world scrolling/panning behind transparent `plate` holes |
| **`plate`** | `0.05 .. 0.25` | Opaque (or transparent `holes: true`) | Clean full-frame backdrop with all moving foreground items removed & redrawn |
| **`cutout`** | `0.40 .. 1.55` | 8-bit RGBA PNG (pixel-locked to `source.png`) | Depth-separated scene objects for Mode A & Mode B |
| **`prop`** | `0.30 .. 1.60` | 8-bit RGBA PNG (independent framing) | Mode B Stagecraft actors/props (e.g., Pose A, Pose B, sailing boat, flying bird, parting left/right cliff) moved via `keyframes` / `x_track` / `scale_track` |

---

## 3. Mode B Stagecraft Decomposition Rule

For multi-scene Mode B films (`collage_render.py`), **do NOT weld moving actors, vehicles, birds, or parting foreground walls into a single static illustration**:
- Generate **clean empty environment plates** (or wide `4:3` / `16:9` panoramic plates for `long_scroll_pan`).
- Generate **parting foreground occluders** as separate left & right RGBA layers so they can slide outward (`x_track: [0, -320]` and `[0, +320]`) for dramatic `Gate-Open` reveals.
- Generate **characters / vehicles as independent `prop` RGBA layers** (including Pose A + Pose B if the character turns/acts inside the same set!) so the camera and character travel independently across hundreds of pixels.

---

## 4. The 7 Native RGBA Extraction Prompting Laws

When using Nano Banana 3 (`image-generator`) or Gemini image-editing models:

1. **Native Ratio Lock First**: Run `scripts/prepare.py` first (`1:1, 2:3, 3:2, 3:4, 4:3, 9:16, 16:9`). Keep `plate` and `cutout` outputs at the exact same ratio as `source.png`.
2. **Structured Creative Brief**: Start with `"Layer extraction for a 2.5D parallax animation."`, point to the exact `source.png`, and reuse ONE verbatim global `style` sentence across every layer of a project.
3. **Geometry Coordinate Lock**: Include `"Keep exactly the same pose, size, position in the frame, lighting, and texture as the reference image."` (omit for standalone `prop` assets).
4. **Native Alpha Request & Forbidden Words**:
   - Include: `"isolated on a transparent background so everything else is fully transparent in the alpha channel. Output as an 8-bit RGBA PNG."`
   - **NEVER write `"checkerboard"`** (models literally paint gray/white squares into the art!).
   - Avoid `"white background"` or `"black background"` unless intentionally using a non-RGBA model + `align.py --auto-matte`.
5. **Solid Opaque Interior Lock**: For sketches, watercolor, cream paper, clouds, snow, or white clothing, **MUST add `"solid opaque fill inside the shapes"`** so interiors stay opaque and never bleed background colors.
6. **Parallax Occlusion Inpainting**:
   - On `cutout`: `"complete any parts hidden behind other objects cleanly"`.
   - On `plate`: `"Remove [X, Y, Z] entirely and seamlessly redraw the background surfaces behind them in the exact same style"`.
7. **Positive Absence Framing**: Prefer `"The rider, banner, and grass are absent"` over `"no rider, no banner"`.

---

## 5. Multi-Backend Compatibility

- **Antigravity**. Check that Nano 3 is available. Inspect the actual output alpha and preserve the original file.
- **External services**. Only send the source image to a provider chosen by the user. Check costs and limits first. Never log credentials.
- **Photoshop / Procreate / ComfyUI / Local Cutouts**: Export layers as PNGs into `layers/raw/` and run `scripts/align.py` directly (pass `--auto-matte` if an upstream tool exported solid white/green backgrounds instead of RGBA).
