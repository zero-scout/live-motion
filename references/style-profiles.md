# Universal Style Profiles (`v2.0`) — Broad Visual Adaptation Matrix

Motion design comes first. Use the following examples for texture and local effects. Choose camera movement independently for each shot.

---

## 1. Bright Anime / Ghibli / Cozy Illustration
- **Typical Layers (`6–9`)**: `sky` (`plate`), `clouds`, `terrain/ground`, `mid_prop` (bike/bench), `hero_structure` (stall/house), `hanging_signs` (multi-box `splits`), `flag/banner`, `steam/smoke`, `fg_grass/foliage` (`depth 1.35–1.55`).
- **Hero Motion Combo**:
  - `cloth_ripple` (`amp: 14–18`, `freq: 2`) on flags/curtains/scarves
  - `splits` + `pendulum_sway` (`deg: 3.5–5.5`) on hanging lanterns/signs
  - `sway` (`amp: 14–22`) on foreground grass & foliage
  - `float` on clouds (`ax: 16`) + `camera` (`ax: 14, ay: 4.5, dolly: 0.015`)
- **Overlays/Transitions (Mode B)**: `mist_glide` (sky-tinted `[238, 244, 248]`), `cinema_subtitle` or clean `editorial_card`.

## 2. Mixed-Media: Rough Sketch / Line Art × Real Photography Window
- **Typical Layers (`4–6`)**: `window_world` (`extend`, `4:3`/`16:9` **real photographic scenery**, `depth -1.4`), `sketch_interior` (`plate`, `holes: true` transparent panes, `solid opaque fill inside the shapes`), `hero_person` (`cutout`), `hair_or_props` (`cutout`), `fg_seat/frame` (`depth 1.25`).
- **Hero Motion Combo**:
  - **`extend_scroll`** (`cycles: 1`, `direction: -1`) on the photographic window — ZERO `line_boil` on the photo!
  - **`line_boil`** (`amp: 1.8–2.2`, `steps: 14`, `scale: 24`) ONLY on hand-drawn sketch layers!
  - **`jolt_bounce`** (`ay: 5.5, freq: 4`) if inside a moving train/bus/car
  - **`sheen`** (`alpha: 0.16`) diagonal glass reflection across the window frame + `cloth_ripple` on hair/curtain.

## 3. Vintage / Surrealist Photo Collage (1950s–70s Magazine / Editorial Art)
- **Typical Layers (`5–7`)**: `vintage_sky` (`plate`), `landscape_base`, `surreal_flow_element` (road/river/ocean-vinyl/stairway), `mechanical_prop` (sewing machine/turntable/clock), `human_subject`, `fg_cutout`.
- **Hero Motion Combo**:
  - Use `flow_scroll` for straight flows. For a winding road, keep the outline fixed and animate markings along a traced path with a separate path animation. The built-in flow_scroll uses one direction and cannot follow a bend.
  - **`jolt_bounce`** (`ay: 4–7`, `freq: 6`, `box` around needle/wheel/hand) for crisp mechanical rhythm
  - For the sewing-machine example, hold the camera still and check the contact point and motion along the road.

## 4. Realistic Photography (Portraits, Street, Travel, Nature, Pets)
- **Typical Layers (`4–6`)**: `sky_or_bg` (`plate`, cleanly inpainted behind subject), `mid_env`, `hero_subject`, `hair_or_garment_or_water`, `fg_bokeh/frame` (`depth 1.35`).
- **Hero Motion Combo**:
  - **Restraint & Optical Realism**: ZERO `line_boil`, ZERO cartoonish `squash`!
  - Realistic optical parallax (`ax: 12–16`, `dolly: 0.016`) + subtle `breathe` (`0.008–0.012`) on portraits/pets
  - `flow_scroll` on waterfalls/ocean/traffic streaks + `sway` on wind-blown hair/coats/trees + optional `rain` / `snow` / `petals` particles.
- **Overlays/Transitions (Mode B)**: `dissolve` or `whip_pan`, minimal `cinema_subtitle` or `editorial_card`.

## 5. Classical Oil Painting / Watercolor / Impressionism
- **Typical Layers (`5–7`)**: `painted_sky` (`plate`), `swirling_clouds_or_stars`, `distant_hills`, `water_surface`, `hero_figures_or_boats`, `fg_trees_or_frame`.
- **Hero Motion Combo**:
  - Painterly `flow_scroll` (slow `dist_px: 35–50`) on Van Gogh skies or Monet water reflections
  - Gentle `rock` + `float` on boats, warm gallery light `sheen`, subtle `sway` on cypress trees/grass
  - Mode B: `organic_wipe` (warm canvas/sepia rim) + `editorial_card` or `title_reveal` (horizontal museum plaque style).

## 6. Cyberpunk / Sci-Fi / Urban Night Photography & Concept Art
- **Typical Layers (`6–8`)**: `city_skyline` (`plate`), `distant_traffic`, `neon_signs` (`cutout` / `splits`), `steam_vents`, `hero_character_or_vehicle`, `fg_rain_or_rail` (`depth 1.45`).
- **Hero Motion Combo**:
  - High-frequency **`flicker`** (`freq: 3–4`, `mode: "bright"`, staggered `splits` across different neon signs!)
  - **`flow_scroll`** on rising street steam + **`particles: rain`** (`count: 95`) + holographic **`sheen`**
  - Mode B: `whip_pan` transitions, glowing cyan/magenta `spline_text` trails, sharp `editorial_card` HUD titles.

## 7. Paper-Cut Diorama / Sculptural Relief / Oriental Scroll / Mythic Epic
- **Typical Layers (Mode B Stagecraft)**: Clean empty layered mountain/palace/ocean plates (`45–55%` breathing sky), separate **left & right parting foreground cliffs/clouds**, independent **`prop` actors** (Pose A + Pose B), independent **boats/birds/flowers**, recurring visual anchor (e.g., photographic moon/sun), and `starfield_sweep`.
- **Hero Motion & Stagecraft Combo**:
  - **Empty stage → independent actor slide-in (`x_track`) → pose swap A→B → parting foregrounds (`gate_open`) → vehicle scaling across depth (`scale_track: [0.55, 1.15]`)**
  - `cloth_ripple` on capes/ribbons + `flow_scroll` on waterfalls/waves + `vignette: 0.35`
  - Overlays: `paper_scroll` (with `seal_text`), `spline_text` (dark ink ribbon + gold characters), `title_reveal` (`orientation: "vertical"` + stamp seal), `starfield_sweep`, transitions `mist_glide` / `organic_wipe` / `curtain_part`.
