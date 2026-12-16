# Motion Recipes, Physics Primitives & Stagecraft Director Spec (`v2.0`)

## 1. Mode A Seamless Loop Guarantee (`scripts/render.py`)

Every periodic motion uses integer harmonics of $\theta = 2\pi \cdot \frac{i}{N}$ ($i \in \{0 \dots N-1\}$):
- **Loop Continuity Gate (`LSCR`)**: $\text{LSCR} = \frac{\Delta(f_{N-1}, f_0)}{\frac{1}{2}(\Delta(f_0, f_1) + \Delta(f_{N-2}, f_{N-1}))}$. Pass criterion: **`0.80 <= LSCR <= 1.20`** (typically `~1.00`).
- **Motion Vitality Gate**: `render.py` automatically outputs `motion_p99` and a 6th-tile **Motion Heatmap** on `loop_verify_strip.jpg`. If `motion_vitality == "TIMID_WARNING"` (`p99 < 3.5`), increase hero motion amplitudes or split more movable cutouts!

### All 13 Mode A Composable Primitives

| `type` | Key Parameters | Physical Effect & Best Targets |
| :--- | :--- | :--- |
| **`cloth_ripple`** | `amp` (10–22), `freq` (2), `waves` (2.0), `anchor` (`top\|bottom\|left\|right`), optional `box` | High-visibility dual-harmonic traveling wave — flags, banners, capes, curtains, long hair |
| **`pendulum_sway`** | `deg` (2.5–6.0), `freq` (1–2), `pivot` `[px,py]`, optional `box` | Multi-harmonic pendulum swing — hanging signs, lanterns, wind chimes, earrings |
| **`extend_scroll`** | `direction` (`-1\|1`), `cycles` (int, Mode A) or `speed_px` (Mode B) | Seamless mirrored continuous scrolling — train/car window exteriors, passing clouds/cities |
| **`flow_scroll`** | `angle_deg` (`90`=down, `-90`=up, `0`=right), `dist_px` (40–90), `cycles` (1–2), optional `box` | Dual half-phase shader advection (zero seam tear!) — waterfalls, rivers, roads feeding through a machine, rising steam, waves |
| **`jolt_bounce`** | `ay` (4–9), `ax` (1–3), `freq` (4–6), optional `box` | Rhythmic multi-harmonic vibration — train carriages, sewing machine needles, machinery, waves |
| **`line_boil`** | `amp` (1.4–2.4), `steps` (12–16), `scale` (20–30), `seed` | Discrete `6–8 fps` boiling ink lines (half-step phase shifted so `f000` and `f_{N-1}` stay on the same step!) |
| **`sway`** | `amp` (6–16), `freq` (1), `waves` (1.1), `anchor`, optional `box` | Smooth wind bend — tall grass, tree branches, flowers, smoke plumes |
| **`float`** | `ax`, `ay`, `fx`, `fy`, `phase`, optional `box` | Smooth Lissajous hovering — clouds, boats, ghosts, floating lanterns |
| **`rock`** | `deg` (1–3), `freq` (1), `pivot` `[px,py]` | Gentle single-harmonic pivot tilt — boats, signs, hanging pots |
| **`breathe`** | `scale` (0.012–0.025), `freq` (1), `pivot`, `axis` (`both\|y\|x`) | Subtle organic breathing — characters, pets, glowing orbs |
| **`bounce`** | `ay`, `squash`, `freq`, `pivot` | Energetic elastic bobbing — cartoon props, playful characters |
| **`flicker`** | `amp` (0.10–0.30), `freq` (2–4), `mode` (`alpha\|bright`) | Pulsing luminosity/opacity — neon signs, lanterns, candle flames, underwater caustics, steam |
| **`sheen`** | `alpha` (0.14–0.28), `width` (0.14), `angle_deg` (28), `freq` (1) | Periodic light reflection sweep (zero-enveloped at endpoints) — window glass, metal, water |
| **`splits`** | `boxes: [[x0,y0,x1,y1], ...]`, `phase_step` (1.1), `motion: {...}` | Expands one motion across N sub-regions with staggered phases (e.g., 5 hanging signs on 1 layer!) |

---

## 2. Mode B Stagecraft Director (`scripts/collage_render.py`)

### Per-Layer Independent Keyframe Choreography
Every layer in a `scenes[].layers[]` item supports **either** full `keyframes` OR concise shorthand tracks:

```json
{
  "name": "hero_actor",
  "kind": "prop",
  "file": "props/hero_pose_a.png",
  "depth": 1.05,
  "keyframes": [
    { "t": 0.0, "x": -380, "y": 20, "scale": 0.85, "opacity": 0.0 },
    { "t": 1.4, "x": -40,  "y": 0,  "scale": 1.00, "opacity": 1.0, "ease": "ease_out" },
    { "t": 3.8, "x": 10,   "y": 0,  "scale": 1.02, "opacity": 1.0, "ease": "linear" },
    { "t": 4.2, "x": 10,   "y": 0,  "scale": 1.02, "opacity": 0.0, "ease": "ease_in" }
  ],
  "motions": [
    { "type": "cloth_ripple", "amp": 12, "anchor": "right", "box": [0.05, 0.45, 0.45, 0.80] }
  ]
}
```
Shorthand alternative: `"enter_at": 1.0, "exit_at": 5.5, "fade_in": 0.6, "fade_out": 0.5, "x_track": [-320, 40], "y_track": [0, 0], "scale_track": [0.65, 1.15], "rot_track": [-2, 1], "ease": "ease_out"`.

**Signature Stagecraft Moves Built Easily With Keyframe Tracks**:
- **Gate-Open / Curtain-Part Reveal**: Put `left_fg` (`x_track: [0, -340]`) and `right_fg` (`x_track: [0, +340]`) in front while camera pushes `zoom_start: 1.02 → zoom_end: 1.18`.
- **Same-Stage Pose Swap**: Overlap `actor_pose_a` (`exit_at: 3.6, fade_out: 0.35`) with `actor_pose_b` (`enter_at: 3.3, fade_in: 0.35`) over the same moving environment!
- **Deep Travel / Sailing**: Move a boat/car/bird with `x_track: [-260, 220], y_track: [-80, 140], scale_track: [0.55, 1.20]` + `rock` + `float`.

### 5 Universal Cinema Transitions (`transition_in`)
- `mist_glide` (`duration`, `direction: "left"|"right"`, `tint: [R,G,B]`, `mist_opacity`) — drifting cloud/fog/light veil sweep
- `organic_wipe` (`duration`, `rim_color: [R,G,B]`, `rim_strength`) — fractal paper/ink/watercolor matte dissolve
- `whip_pan` (`duration`, `direction: "left"|"right"|"up"|"down"`) — fast motion-blurred directional camera whip
- `curtain_part` (`duration`) — split-screen horizontal reveal
- `dissolve` (`duration`) — smooth cinematic cross-dissolve

### 6 Pluggable Style-Agnostic Overlays (`overlays` / `global_overlays`)
- `editorial_card`: clean modern floating magazine card (`text`, `x`, `y`, `bg_color`, `text_color`, `border_color`)
- `paper_scroll`: deckle/double-frame textured banner + optional chop seal (`text`, `seal_text`, `seal_color`)
- `cinema_subtitle`: minimal shadowed film caption (`text`, `x`, `y`, `font_style: "sans"|"serif"`)
- `spline_text`: tapered brush/neon/ribbon stroke + sequential characters blooming along cubic Bézier `points` (`stroke_color`, `text_color`, `draw_dur`)
- `title_reveal`: staggered `vertical` or `horizontal` title + side/bottom `subtitle` + optional animated `seal_text` stamp (`seal_at`, `seal_x`, `seal_y`)
- `starfield_sweep`: diagonal atmospheric stardust/foil/bokeh band sweeping across `p0 → p1` (`tint`, `accent`, `count`)
