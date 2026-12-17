# Live Motion

**把一张插画做成能循环播放的实况图。** 给 Antigravity 里的 Gemini 一张图，让它规划拆层、处理遮挡、写动画代码，再用本地脚本渲染和检查循环。

> [!IMPORTANT]
> **复现视频里的自动拆层，需要能调用 Nano Banana 3。**
>
> - **Antigravity** 用[内置图片工具](https://antigravity.google/blog/nano-banana-3/)拆层和补底。请确认当前账号能使用 Nano Banana 3，且有可用额度。
> - **其他 Agent** 从 v1.1.0 起已内置 [Nano 3 API 调用脚本](references/nano3.md)。安装后给 Agent 配置自己的 `GEMINI_API_KEY` 即可调用，无需另写接口。密钥和额度由使用者提供。已通过离线模拟测试，**尚未实测付费调用**。
>
> **已有分层 PNG、运行[纸船示例](#先试纸船)或封装现成 MP4** 都可以跳过生图，无需 Nano Banana 3。

**[下载 live-motion.zip](https://github.com/zero-scout/live-motion/releases/latest/download/live-motion.zip)** · [English](README_EN.md) · [无 API 示例](#先试纸船)

| 今天晒云 | 洗衣机里的潮汐 | 听见一条河 |
| :---: | :---: | :---: |
| ![女孩伸手够晾衣绳上的云](assets/preview/cloud.gif) | ![纸船迎着洗衣机里的海浪](assets/preview/tide.gif) | ![河水从留声机的喇叭口流出](assets/preview/river.gif) |

这三幅作品都经过人工细调。网页预览为降帧 GIF，成片按 60 fps 渲染。仓库提供工具和可运行示例，未包含三幅作品的原画、分层工程和专用动画脚本。

## 其他 Agent 怎么用

将下方安装要求交给能运行 Python 的 Agent。先在 [Google AI Studio](https://aistudio.google.com/apikey) 获取有模型权限的密钥，在 Agent 的环境变量中配置 `GEMINI_API_KEY`，不要把密钥发到聊天里。

> 从 https://github.com/zero-scout/live-motion 的最新正式 Release 下载 live-motion.zip 并校验 SHA256SUMS.txt。安装到你能发现的当前项目 Skill 目录，遇到同名目录先停下。检查 Python 3.11、requirements.txt 和带 libx264 的 FFmpeg，并运行包内 scripts/nano3.py 检查密钥是否可见。不要显示密钥。

装好后附上插画，告诉 Agent「用 live-motion 把这张图做成实况。先给我看拆层计划，等我同意后再上传图片调用 Nano 3」。一次请求可以返回 3–6 层，Google 可能按用量计费。详见[操作示例](references/nano3.md)。

## 在 Antigravity 里安装

**跟着视频安装**

在 Antigravity 打开目标项目，将仓库链接和这句话一起发给 Gemini。

```text
https://github.com/zero-scout/live-motion
帮我把这个 Skill 装到当前项目里。请从这个仓库的最新正式 Release 下载 live-motion.zip，核对 SHA256SUMS.txt，解压到 .agents/skills/。如果有同名目录先停下。确认 .agents/skills/live-motion/SKILL.md 和 scripts/ 在同一层，检查 Python、依赖和带 libx264 的 FFmpeg，缺什么先告诉我，不改全局配置。
```

安装完成后直接看下面第 3 步。如果 Gemini 无法访问 GitHub，按下面的步骤手动下载安装包。

**手动下载**

1. 从 [Releases](https://github.com/zero-scout/live-motion/releases/latest) 下载 **live-motion.zip**，放到要使用的项目根目录。GitHub 自动生成的 Source code 压缩包目录结构不同。
2. 在 Antigravity 打开该项目，将下面这段话发给 Gemini。

> 把项目根目录下的 live-motion.zip 解压到 .agents/skills/，只安装到当前项目。遇到同名目录先停下。确认 .agents/skills/live-motion/SKILL.md 与 scripts/ 在同一层。检查 Python、requirements.txt 中的依赖和带 libx264 的 FFmpeg，先报告缺项，不改全局配置。

3. 在同一项目新开对话，输入 `/live-motion`，附上一张插画。如果找不到命令，先核对目录，确认没有多一层 `live-motion/`，再重新打开项目。参见 [Antigravity 的 Skill 安装说明](https://antigravity.google/docs/skills/)。

```text
/live-motion 帮我把这张图做成 2.5 秒的循环实况图。
先说说哪里动、哪里保持稳定。保留原画笔触，镜头克制一点。
用可用的内置图片工具补底、拆层。若要改用付费 API，先停下告诉我。
请导出单遍 MP4、安卓实况 JPG、传输 ZIP，并检查循环接缝。
```

**图片工具和本地脚本分工不同。** Nano Banana 3 等图片工具负责补底和提取透明层，是否可用取决于客户端和账号。Skill 不提供模型额度。已有分层 PNG 可以跳过生图。需要手工核对细小物体、手指和遮挡边缘，运动复杂时要单独写动画脚本。

## 先试纸船

这个示例会生成一艘随波浪起伏的小纸船，验证渲染、循环检测和实况封装。它不调用图片模型，也不需要 API Key。

准备 Python 3.11、带 libx264 的 FFmpeg，确保终端能运行 `ffmpeg -version`。在解压后的 `live-motion` 目录内使用独立的 Python 环境。Windows PowerShell 可以直接运行下列命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe examples/first_loop.py first-run
```

macOS 或 Linux 使用 `.venv/bin/python` 替换上面两处 `.\.venv\Scripts\python.exe`。在 Agent 里运行后续任务时也请指定同一个 Python 环境。重复运行示例请换一个新目录名。

打开 `first-run/output/` 查看结果。

| 文件 | 用途 |
| --- | --- |
| `live_loop.mp4` | 单遍循环，可用来封装实况 |
| `live_loop_3x.mp4` | 连播三遍，检查每次回到开头时有没有跳动 |
| `loop_verify_strip.jpg` 和 `loop_audit.json` | 查看关键帧、运动区域和接缝指标 |
| `MVIMG_*_MP.jpg` 和同名 ZIP | 安卓动态照片和用于传输的压缩包 |
| `motion_photo_audit.json` | 检查嵌入视频与循环接缝 |

## 直接把 MP4 封装成实况

已有 **2–3 秒、60 fps、单遍无缝循环** 的视频可以跳过拆层。下列命令中的 `python` 指已安装依赖的环境。

```bash
python scripts/motion_photo.py "my-loop.mp4" --output-dir "phone-copy"
```

预设会生成静音手机副本，长边最多 768 像素。以文件方式把 ZIP 传到手机，解压到 Pictures，保留 JPG 的文件名和原始字节，再用系统相册打开。通过聊天软件按图片发送可能丢失动态部分。

作者在一台 Redmi 上用《今天晒云》验证过抖音评论发布后仍可播放。其他设备、相册和账号需实测。当前不导出 iOS Live Photo。接缝检查通过只表示首尾衔接满足检测条件，仍需目视检查局部动作。

## 继续探索

- [Skill 入口](SKILL.md) · [拆层与补底](references/layer-planning.md) · [局部动作](references/local-actions.md) · [场景专用脚本](references/scene-code.md)
- [纸船完整代码](examples/first_loop.py) · [多平面拼贴配置](examples/mode_b_stagecraft.json)。JSON 示例仅作配置参考，需要配套图层才可渲染。
- 本地测试用 `python -m unittest discover -s tests -v`。缺少 FFmpeg 时部分测试会跳过。

## 许可

代码、文档及示例配置采用 [MIT 许可证](LICENSE)。`assets/preview/` 下的三幅预览作品保留原作者权利，仅供展示，不随代码授权。使用自备图片前请确认有权处理和发布。

数字游民 Zero · 永远对 AI 保持好奇
