# Live Motion

Turn a still illustration into a seamless loop and an Android Motion Photo. The agent plans the layers and movement. Local Python scripts align the layers, render the frames and check the loop.

> [!IMPORTANT]
> **To reproduce the video's automatic layer extraction, your agent needs access to Nano Banana 3.**
>
> - **Antigravity** uses its [built-in image tool](https://antigravity.google/blog/nano-banana-3/) to extract layers and fill occlusions. Check model access and available quota for your account.
> - **Other agents** can use the [bundled Gemini API client](references/nano3.md) from v1.1.0. Set your own `GEMINI_API_KEY` in the agent environment. Credentials and quota are not included. **Tested with mock responses only. No paid API call has been verified.**
>
> You can use existing PNG layers, run the paper boat demo or package an existing MP4 without Nano Banana 3.

**[Download live-motion.zip](https://github.com/zero-scout/live-motion/releases/latest/download/live-motion.zip)** · [中文说明](README.md)

| Cloud on a clothesline | Tide in the washer | A river of sound |
| :---: | :---: | :---: |
| ![A child reaches for a cloud](assets/preview/cloud.gif) | ![A paper boat rides a wave](assets/preview/tide.gif) | ![A river flows from a gramophone](assets/preview/river.gif) |

All three pieces were tuned by hand. The GIFs are reduced-frame-rate previews. The original art, project layers and custom animation scripts for these three pieces are not bundled.

## Other agents

Install the latest verified release ZIP in the project's skill directory. The agent needs Python 3.11, the packages in requirements.txt and FFmpeg with libx264. Get a key from [Google AI Studio](https://aistudio.google.com/apikey), keep it out of chat and set it in the agent environment. Run `python scripts/nano3.py` from the skill directory to check visibility offline. Attach an illustration and ask the agent to plan the layers first. Approve the upload to Google and possible charges before sending. A single request can produce 3–6 images.

## Use it in Antigravity

**Install from the repository link**

Open the target project and paste both lines into Gemini.

```text
https://github.com/zero-scout/live-motion
Install this skill in the current project only. Download live-motion.zip from the latest stable release, verify it against SHA256SUMS.txt and extract it into .agents/skills/. Stop if the destination already exists. Check that .agents/skills/live-motion/SKILL.md is next to scripts/. Report missing Python dependencies or FFmpeg with libx264 and leave global settings unchanged.
```

Once installed, skip to step 3. If Gemini cannot access GitHub, download the ZIP manually.

**Manual download**

1. Download **live-motion.zip** from the [latest release](https://github.com/zero-scout/live-motion/releases/latest). GitHub's automatic source archive has a different folder layout.
2. Extract the ZIP into `.agents/skills/` at your project root. If a copy exists, check it before replacing anything. You should see `.agents/skills/live-motion/SKILL.md` next to the `scripts/` directory.
3. Open a new conversation in the same project, attach your illustration and try the following request. If the command is missing, check for a duplicate nested folder, reopen the project and consult the [Antigravity skills guide](https://antigravity.google/docs/skills/).

```text
/live-motion Make a 2.5-second seamless loop from this image.
Tell me what should move and what must stay anchored. Preserve the brushwork.
Use the built-in image tool to fill occlusions and extract layers if available.
Ask before switching to a paid service. Render the loop, check the seam
and export an Android Motion Photo plus a transfer ZIP.
```

Layer extraction requires a capable image tool such as Nano Banana 3 or your own transparent PNGs. Model access and quota depend on your account. For tricky occlusion or motion, inspect the edges and use the [custom scene guide](references/scene-code.md).

## Try an offline render

Install Python 3.11 and make sure FFmpeg with libx264 is on PATH. From the extracted skill directory, run these commands in Windows PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe examples/first_loop.py first-run
```

On macOS or Linux use `.venv/bin/python` as the interpreter after creating the environment. Tell the agent to use that interpreter too. Use a new destination for each run.

The [paper boat demo](examples/first_loop.py) runs without API keys. In `first-run/output/`, play `live_loop_3x.mp4` to inspect the motion. Keep `live_loop.mp4` for further processing. Review `loop_audit.json`, `loop_verify_strip.jpg` and `motion_photo_audit.json`. The JSON templates in `examples/` need their own matching artwork.

## Package an existing loop

For a **single 2–3 second loop at 60 fps**, run the following in the configured Python environment.

```bash
python scripts/motion_photo.py "my-loop.mp4" --output-dir "phone-copy"
```

The mobile copy has no audio and a maximum long edge of 768 pixels. Transfer the ZIP as a file, extract the original `MVIMG_*_MP.jpg` into Pictures and open it in the native gallery. Recompressing the JPEG can remove its embedded video.

The creator confirmed playback after posting the cloud example in a Douyin comment on one Redmi device. Other devices, galleries and accounts may behave differently. This preset does not produce iOS Live Photos.

Run the test suite with `python -m unittest discover -s tests -v`. Some tests require FFmpeg and otherwise skip.

## License

The software, documentation and example configurations use the [MIT License](LICENSE). The three artworks under `assets/preview/` are for display only and are excluded from this license. Use artwork you have permission to process and share.

By 数字游民 Zero
