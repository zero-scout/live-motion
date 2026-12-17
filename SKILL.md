---
name: live-motion
description: >-
  为静态照片或插画制作 2.5D 循环动图和多层拼贴短片。适用于 Nano 3 拆层、按图设计动效、导出 MP4、将单遍视频封装为安卓实况照片 JPG。支持 Antigravity、Redmi 实况动图和抖音图片评论素材制作。
---

# `live-motion` — Layered live loops and stagecraft films

## 单图 Live 交付

收到单图 Live 动图、安卓实况、Redmi 或抖音动态图片评论需求时，在单遍 MP4、三连播和工程之外，一并交付实况 JPG、原文件传输 ZIP 和检查结果。只要视频、拆层或计划时按要求停下。此封装预设用于 2–3 秒、60 fps 的单遍循环，不能用于 iOS Live Photo 或整段教程。

- 通用渲染用 `python "<skill_dir>/scripts/render.py" "<scene_dir>" --motion-photo`。专项场景在 `export_custom` 传入 `motion_photo=True`。两条路径都先检查源循环。
- 已有合格单遍 MP4 时跳过生图和重新渲染，直接执行 `python "<skill_dir>/scripts/motion_photo.py" "<单遍.mp4>" --output-dir "<独立输出目录>"`。不要选三遍预览。已有同名成果时另用新目录。
- 查验 `motion_photo_audit.json` 的 round_trip 和 seam.pass，以及同目录下的 MVIMG_*_MP.jpg 和同名 ZIP。手机副本保留比例，长边至多 768，取首帧作封面，视频静音。失败时保留源 MP4、说明错误，不把旧 JPG 当成本次输出。
- 让用户以文件方式传输 ZIP，手机解压到 Pictures 后用系统相册打开。保留文件名，避免聊天软件以图片方式重压。文件检查、相册播放和发出后播放分开说明。不得据一次实测推断所有机型或账号可用，不主动发送评论。

## 单图任务的执行约定

**选拆层工具**。已有图层直接核验。Antigravity 优先内置 Nano Banana 3。其他 Agent 从单图自动拆层时直接使用随包的 [Nano 3 调用脚本](references/nano3.md)，无需另写 HTTP 客户端。先运行 `python "<skill_dir>/scripts/nano3.py"` 离线检查凭据是否存在，切勿打印密钥或要求用户发到聊天里。脚本只读环境变量，未提供密钥时说明配置方法，或接收现成 PNG。切换服务、上传图片及可能产生费用的请求须先得到授权。内置工具限流时不要自动切换 API。

拿到一张静图并要求制作 Live 动图时走 Mode A。从本文件所在目录读取脚本与参考，先检查 Python、numpy、OpenCV、Pillow 和带 libx264 的 ffmpeg。把所有新文件写到独立的场景目录。原始图片只读。先看图，再准备输入、设计拆层、调用可用的图像工具、核对透明边缘、渲染、检查成片并交付。若用户仅要求计划或拆层，按所要求的阶段停下。

在 Antigravity 需要生成图层时，优先使用客户端内置 Nano Banana 3。每层从同一张 source.png 开始，原始响应按真实扩展名保存在 layers/raw。记录真实工具、调用次数与文件名，遇到容量不足或额外付费提示时保留已有结果并报告。不要擅自切换 API 或伪造图层。已有完整分层直接进入核验。

在 plan.json 写入 scene 和 layers 数组。每项写 name、kind、raw（相对场景目录）和 depth。示例为 `{"name":"00_plate","kind":"plate","raw":"layers/raw/00_plate.jpg","depth":0.4}`。运动层与贴合部件另记像素锚点和动作关系。先独立判断主动作，再选择通用 motion.json 或 [专项场景代码](references/scene-code.md)。两条路径都必须交付可重跑的配置或脚本、真实 MP4 和检查结果。不要只输出提示词或让用户代写代码。仅导出 MP4 时明确手机实况与发布尚未验证。

### 有生图次数上限时

下面手动预约只适用于脚本以外的工具。`nano3.py --send` 内部已经调用 reserve，一次请求可能生成 3–6 张图，不能把请求上限当作图片或费用上限。

按用户的上限 N 排序，先取主动作和补洞所需图层。能从已有素材或代码得到的效果不用生图。每次发起前，串行执行 `python <skill_dir>/scripts/reserve.py <scene_dir> N 层名`，成功后只发一次、只要一稿。工具返回后，在 notes.md 按序记结果、错误码、产出和采用文件。失败、超时和重试均占次数，不清空 attempts，也不另开目录重置同一任务的预算。命令失败即停止发起请求，用已有素材继续可做的工作，列出缺层。

记录器只约束按此流程发出的外层请求。禁止子任务自行重试或出多稿。若用户严格限制底层生成次数而工具不能保证单次单稿，先说明限制并停在调用前。交付时分别列出请求数、确认出图数和采用层数，无法核实的数字写未知。

## Choose Your Mode

| Mode | Script | Best For | Key Output |
| :--- | :--- | :--- | :--- |
| **Mode A · Vivid 2.5D Live Loop** | `scripts/render.py` | Animating any single static image into a `2.0–3.0s @ 60fps` seamless loop (`seam ratio ∈ [0.80, 1.20]`) | `live_loop.mp4`, `live_loop_3x.mp4`, `loop_verify_strip.jpg`, `loop_audit.json` |
| **Mode B · Multi-Plane Stagecraft Film** | `scripts/collage_render.py` | Directing multi-scene `15–45s @ 60fps` One-Shot films with independent layer entrances, pose swaps, vehicle travel, parting foregrounds, cinema transitions & pluggable title/spline overlays | `collage_epic.mp4`, `*_contact_sheet.jpg` |

---

## 5-Step Universal Production Pipeline

All commands below assume `<skill_dir>` is the folder containing this `SKILL.md`.

### Step 1 · Prepare Aspect Ratio (`scripts/prepare.py`)
Center-crop the source image to its nearest native ratio (`1:1, 2:3, 3:2, 3:4, 4:3, 9:16, 16:9`) so extracted layers stay geometrically pixel-locked:

```bash
python <skill_dir>/scripts/prepare.py <input_image> <scene_dir>
```

### Step 2 · Fine-Grained Movability Audit & Style Profile (`plan.json`)
**每张图单独设计运动。** 拆层之前先用一句话描述观众会看见什么在动、什么保持稳定、镜头是否需要移动。看参考视频时先排除卡片进退场和外框位移。连续展示多张图时逐张判断，换图就重新选运动方式。
Read [`references/layer-planning.md`](references/layer-planning.md) and [`references/style-profiles.md`](references/style-profiles.md), inspect `<scene_dir>/source.png`, then write `<scene_dir>/plan.json`:
- **Mode A**: Separate moving objects, their supports, and any revealed background in back-to-front order. Choose the layer count and depth for the action. Keep stationary areas together.
- **Mode B (Stagecraft)**: Never weld moving actors, vehicles, birds, or parting left/right canyon walls into the background plate! Plan **clean environment plates + independent `prop` / `cutout` actor layers** (including Pose A / Pose B swaps if the character turns or acts mid-scene!).

### Step 3 · Acquire RGBA Layers (Multi-Backend Compatible)
Choose whichever layer source fits your environment (detailed templates in [`references/layer-planning.md`](references/layer-planning.md)):
1. **Native RGBA extraction**. Use the available built-in tool and verify actual dimensions and alpha for each result.
2. **Bundled Gemini API client**. Follow [Nano Banana 3](references/nano3.md) for a 3–6 layer plan. Run `python "<skill_dir>/scripts/nano3.py" "<scene_dir>"` offline first. Only after authorization for upload and possible billing, append `--send` for one request. On success run Step 4. On failure stop and report, without retrying or switching providers.
3. **Bring-Your-Own-Layers (Photoshop / Procreate / ComfyUI / PSD export / Pre-extracted Nano Banana 3 PNGs)**: Drop PNGs directly into `<scene_dir>/layers/raw/`.

> **Codex / Pre-Extracted Layers Fast Track (No Image-Gen Tool Needed)**:
> If the user hands you a folder that already contains extracted PNG layers (in `layers/raw/` or `layers/aligned/`), **skip Step 3 immediately** — do NOT ask how to call an image generator. Instead:
> 1. Inspect the layers (or run `scripts/align.py` if only `layers/raw/` exists; add `--auto-matte` only if a cutout is opaque RGB).
> 2. Read `layers/sheet.jpg` and `source.png` to locate exact normalized `[x0, y0, x1, y1]` boxes and `[px, py]` pivots for every flexible/hanging/flowing element.
> 3. Decide the motion independently for this image using the Mode A guidance below, or plan Mode B stagecraft tracks. Use [style profiles](references/style-profiles.md) for material-specific details.
> 4. Render with `scripts/render.py` / `scripts/collage_render.py`, then review the final video and the audit checks below. For pets, inspect blink timing separately from camera movement.

### Mode A · 逐图选择运动方式

先找画面里最有意思的动作。下面是三个参考例子，其他画面可以有自己的方案。

| 参考画面 | 要让观众看到什么 | 镜头和拆层 |
| --- | --- | --- |
| 小摊、《今天晒云》 | 主体相对稳定，远云和近景朝相反方向移动 | 需要这种空间感时才选 [Zero V4](references/zero-v4.md)。按实际支点分组，保留局部风动。 |
| 火车窗边 | 隔着手绘车厢看窗外实景掠过 | 稳住窗框，窗外单独滚动，人物随车轻晃，手绘线条轻微抖动。只让窗外景物通过透明窗洞显现。 |
| 缝纫机与公路 | 白色虚线顺着弯道行进，像从针脚里缝出一条路 | 构图基本固定，分开路面、标线和针头。沿曲线移动标线，保持道路轮廓和手的接触点稳定。 |

新建 motion.json 时根据动作明确填写 camera。固定镜头用 `"camera":{"ax":0,"ay":0,"dolly":0,"zoom":1}`，省略 camera 会启用旧版摇移。仅在有意使用第一类反向视差时写入 `"preset":"zero-v4"` 和实际 focus。保留已有项目明确指定的镜头。验收时逐张核对主要动作，尤其注意局部运动能否在固定镜头下成立。

### Mode A · Local actions

Plan one visible action, its trigger and a delayed response. Check [local action recipes](references/local-actions.md) before writing motion.json for pets, reflective surfaces, weather or hanging fabric. The renderer uses the supplied boxes and masks. Measure them on each source. No automatic scene segmentation happens at render time.

### Mode A · Portraits and pets (experimental)
For a pet close-up, inspect the eyes at full size. Ask for the head with intact open eyes, plus one same-canvas RGBA mask with separate opaque eye shapes and a transparent background. Include visible eye openings only. Keep glints and brows out of the mask. In the layer plan, keep the mask for alignment. In the motion config, put `{"type":"blink","mask":"05_eyes","start":0.412,"close":0.055,"hold":0.022,"open":0.112}` on the **head** layer, replacing `05_eyes` with the aligned mask filename without extension. Omit the separate eye overlay from the motion layer list, or it will cover the blink. The numbers are fractions of one loop. This approximation draws lids from adjacent fur and only fits unobstructed front or three-quarter pet eyes with sufficient surrounding fur. Skip it if the mask is unreliable. Review the eye corners at full closure and mid-blink. Keep muzzle, whisker roots and head at the same depth and use matching parent transforms. Avoid artificial bokeh and dust on a close-up unless present in the source.

For any scene, preserve visible contact shadows and reflected light when extracting a plate. Compare visible pixels outside the removed objects. Limit new content to occluded regions, and split reflections that must travel with their source. Check a locked camera pass without particles if global motion dominates.

### Step 4 · Clean, Sub-Pixel Align & Visually Verify (`scripts/align.py`)
```bash
python <skill_dir>/scripts/align.py <scene_dir>
# Add --auto-matte ONLY if your image backend returned opaque solid-color backgrounds instead of RGBA
```
- Zeroes invisible alpha specks (`alpha < 16 → 0`), runs MAD-gated OpenCV ECC sub-pixel alignment + gentle median RGB tone match, and auto-generates:
  - `<scene_dir>/layers/composite.jpg` (Original vs Reconstructed + MAD error)
  - `<scene_dir>/layers/sheet.jpg` (Adaptive light/dark checkerboard Sprite Sheet)
- **MANDATORY VISUAL QA**: Open BOTH sheets before animating. Report failed layers and fix only the affected layer within the authorized generation budget.
- 在 plan.json 顶层用 `"lighting_checks":{"shadow":[x0,y0,x1,y1]}` 标记原图关键投影、反光或接触面，使用左上原点像素、右下不含。仅填写实际存在的区域。对照 align_report.json 中的亮度变化与 composite.jpg，检查影子是否消失、残留或重复。固定投影留在受光面，随主体运动的投影单独处理，不能以全图平均误差替代局部判断。

### Step 5 · Choreograph Hero Physics / Stagecraft & Render

**先判断内置动作能否实现关键效果。** 涉及随路径加速、前后遮挡、传播延迟、复杂支点或局部物理联动时，按 [专项场景代码](references/scene-code.md) 写并运行场景自己的 animate.py，调用 export_custom 交付。不要把新动作名直接写入通用 JSON。仅在通用动作足够时执行下面的 render.py 命令。
Use [motion recipes](references/motion-recipes.md) to implement the chosen action. Treat the values in [style profiles](references/style-profiles.md) and examples as scene-specific suggestions.

交付前核对主动作。通用路径查看 local_motion.png，专项代码输出锁镜头、关闭全局粒子的局部对照，至少看起始、峰值和回落。记录主动部位、延迟响应、固定支点和可见瑕疵。只有整体漂移时先改局部。接缝合格仅代表循环边界通过，不能代替动作和投影验收。

- **Mode A (`scripts/render.py`)**. Choose one or two readable local actions. Keep the camera restrained and use `local_motion.png` to locate changes before camera motion and global particles. Look for movement at the chosen subject and inspect a few frames around the action.
  ```bash
  python <skill_dir>/scripts/render.py <scene_dir>
  ```
  Verify `output/loop_audit.json` after export. Both `local_seam_ratio` (raw) and `decoded.local_seam_ratio` (MP4) must be in [0.80, 1.20] for `pass: true`. Inspect the decoded loop, heatmap and actual subject motion. Zero V4 defaults to all-intra CRF 16. The legacy camera defaults to CRF 15. If only the decoded seam fails, try top-level `"all_intra": true, "crf": 16` in motion.json and export using `--output-dir <new_dir>`. This encodes independent frames, which can increase file size. Check the new output again. Report the measured scores, file size and any failures. Treat motion ratings as diagnostic. Never increase camera movement just to reach a score. MP4 export alone does not verify device Live Photo compatibility.

- **Mode B (`scripts/collage_render.py`)**: Choreograph per-layer `keyframes` / `x_track` / `scale_track` / `enter_at` / `exit_at` tracks + cinematic camera moves + transitions (`mist_glide`, `organic_wipe`, `whip_pan`, `curtain_part`, `dissolve`) + optional style-matched `overlays` (`editorial_card`, `paper_scroll`, `cinema_subtitle`, `spline_text`, `title_reveal`, `starfield_sweep`):
  ```bash
  python <skill_dir>/scripts/collage_render.py collage.json
  ```
  Inspect `output/*_contact_sheet.jpg` to verify pacing, entrances, transitions, and typography readability.
