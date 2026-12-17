# Nano Banana 3 · 单图拆层

`scripts/nano3.py` 已包含 Google Gemini API 请求和返回图层的处理。适用场景为一张静图、一个补全的背景与 2–5 个透明前景。仅用项目已有 Python 依赖。已通过模拟响应测试，尚未实测付费调用。

## 配置一次

1. 在 [Google AI Studio](https://aistudio.google.com/apikey) 为自己的项目创建有模型权限和额度的 API Key。
2. 在 Agent 的密钥设置或启动环境中配置 `GEMINI_API_KEY`，也支持 `GOOGLE_API_KEY`。两者都有时此脚本优先前者。让 Agent 的 Python 子进程继承变量，必要时重启客户端。不要把密钥写入项目、提示词、命令参数或聊天。
3. 从已安装的 live-motion 目录运行 `python scripts/nano3.py`。显示 `key present` 仅表示能读取环境变量，未联网验证密钥、权限或余额。安装 Skill 不会代办 Google 账号、授权或计费。

## Agent 操作

先确认用户有权上传图片，并已了解 Google 会收到图像和拆层描述，可能产生费用。若授权只涵盖客户端内置工具，禁止自动转调 API。

1. 执行 `python scripts/prepare.py input.jpg scene`。从 `scene/source.png` 设计由后向前的 `scene/plan.json`。首层必须是 `plate`，其他层均为 `cutout`，用 `extract` 描述具体对象和边界。文件名由 `name` 自动生成，省略 `raw` 即可。使用简短的英文、数字、下划线、连字符。以下示例按实际图片替换。

```json
{
  "scene": "coast",
  "layers": [
    {"name": "00_plate", "kind": "plate", "depth": 0.3},
    {"name": "01_cloud", "kind": "cutout", "depth": 0.6, "extract": "the single white cloud above the horizon"},
    {"name": "02_boat", "kind": "cutout", "depth": 1.0, "extract": "the red paper boat, excluding the water"}
  ]
}
```

2. `python scripts/nano3.py scene` 离线检查计划和文件。确认凭据可见、用户授权向 Google 发送原图和描述并使用额度后，才执行 `python scripts/nano3.py scene --send`。一次请求生成多张 PNG，费用取决于模型和产出，不能视为一张图的费用。
3. 默认当前场景上限为一次请求。如有用户指定的请求上限 N，从首次请求起使用同一 `--limit N`。一次执行仍只发一次，超时和限流也计数。不得清理 attempts、擅自提高限额或换目录重试。脚本使用官方 [v1beta Interactions API](https://ai.google.dev/gemini-api/docs/image-generation#layer-decomposition)，固定模型 `gemini-nano-banana-3`，请求 1K PNG，设置 `store=false`，超时 360 秒。
4. 成功后检查 `layers/raw/` 中的顺序和对象。执行 `python scripts/align.py scene`，查看图层表、原位叠图、透明边缘和补洞。根据结果编排动效，继续 SKILL.md 的渲染和封装步骤。通过文件检查不保证语义或几何对齐。
5. 返回层数、画幅或透明度异常时停下，检查 `attempts/NNN-images/` 中已收到的图层。HTTP 401/403 先检查权限，429 核对额度，超时先查是否已计费。不要自动重试。已有原始或对齐图层时，脚本拒绝覆盖。

## Other agents

Use your own Google project and set `GEMINI_API_KEY` in the agent's environment. Run `python scripts/nano3.py` to check visibility without displaying the key. Create the plan above after preparation, then run `python scripts/nano3.py scene` for an offline preflight. Only with permission to upload and incur charges, add `--send` once. Run `python scripts/align.py scene` and inspect the result. Do not retry on failure. Only mocked API responses have been tested.
