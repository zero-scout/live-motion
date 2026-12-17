"""Decompose a prepared scene with one opt-in Gemini API request."""
import argparse
import base64
import http.client
import io
import json
import os
from pathlib import Path
import re
import sys

from PIL import Image
from prepare import pick_ratio
from reserve import reserve

MODEL = "gemini-nano-banana-3"
HOST = "generativelanguage.googleapis.com"


def api_key():
    return os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("GOOGLE_API_KEY", "").strip()


def build(scene):
    for path in (scene / "layers", scene / "layers/raw", scene / "layers/aligned", scene / "attempts"):
        if path.resolve() != path:
            raise ValueError("Use a scene without linked layer or attempt directories.")
    for path in (scene / "layers/raw", scene / "layers/aligned"):
        if path.exists() and any(path.iterdir()):
            raise ValueError("Layers exist. Do not overwrite them or repeat a paid request.")
    source = scene / "source.png"
    if source.resolve() != source:
        raise ValueError("source.png must be a regular file in the scene.")
    data = source.read_bytes()
    with Image.open(io.BytesIO(data), formats=["PNG"]) as im:
        w, h = im.size
        im.verify()
    ratio, rw, rh = pick_ratio(w, h)
    if abs(w * rh / (h * rw) - 1) > .02:
        raise ValueError("Unsupported source ratio. Run prepare.py first.")
    layers = json.loads((scene / "plan.json").read_text("utf-8-sig"))["layers"]
    if not isinstance(layers, list) or not 3 <= len(layers) <= 6:
        raise ValueError("Plan 3 to 6 layers including the background.")
    names = []
    terms = ["(1) Fully opaque clean background. Remove and inpaint behind all listed subjects."]
    for i, spec in enumerate(layers):
        name = spec["name"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name) or Path(name).is_reserved() or name.lower() in names:
            raise ValueError("Use unique short ASCII layer names with letters, digits, _ or -.")
        names.append(name.lower())
        raw = f"layers/raw/{name}.png"
        if spec.get("raw", raw) != raw or spec.get("kind", "cutout") != ("cutout" if i else "plate"):
            raise ValueError("Use a plate then cutouts, each at layers/raw/<name>.png.")
        if i:
            desc = spec.get("extract", "").strip()
            if not 1 <= len(desc) <= 500:
                raise ValueError(f"Add a short visual description in 'extract' for {name}.")
            terms.append(f"({i+1}) Only {desc}, isolated on transparent background.")
    prompt = (f"Decompose into exactly {len(layers)} separate registered full-canvas PNG layers "
              "in this back-to-front order. Preserve exact coordinates, scale and brushwork. "
              "No cropping, recentering, labels, contact sheet or composite. " + " ".join(terms))
    body = {
        "model": MODEL, "store": False,
        "input": [{"type": "image", "mime_type": "image/png", "data": base64.b64encode(data).decode()},
                  {"type": "text", "text": prompt}],
        "generation_config": {"thinking_level": "high"},
        "response_format": {"type": "image", "mime_type": "image/png",
                            "aspect_ratio": ratio, "image_size": "1K"},
    }
    return [s["name"] for s in layers], body


def post(body, key):
    # Fixed HTTPS host, no redirect following, no retries or response-body logging.
    conn = http.client.HTTPSConnection(HOST, timeout=360)
    try:
        conn.request("POST", "/v1beta/interactions", json.dumps(body).encode(),
                     {"Content-Type": "application/json", "Api-Revision": "2026-05-20",
                      "x-goog-api-key": key})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"Gemini HTTP {response.status}. Check access, quota or request. No retry.")
        return json.load(response)
    finally:
        conn.close()


def save(scene, names, ratio, response, attempt):
    blocks = [b for step in response["steps"] if step["type"] == "model_output"
              for b in step["content"] if b["type"] == "image"]
    stage = scene / "attempts" / f"{attempt:03}-images"
    stage.mkdir()
    for i, block in enumerate(blocks):
        data = base64.b64decode(block["data"], validate=True)
        stem = names[i] if len(blocks) == len(names) else i
        (stage / f"{stem}.png").write_bytes(data)
    if response.get("status", "completed") != "completed" or len(blocks) != len(names):
        raise ValueError(f"Expected {len(names)} complete layers, received {len(blocks)}. Inspect attempts/.")
    _, rw, rh = pick_ratio(1, 1, ratio)
    for i, name in enumerate(names):
        path = stage / f"{name}.png"
        with Image.open(path, formats=["PNG"]) as im:
            if i == 0:
                size = im.size
            if im.size != size or abs(im.width * rh / (im.height * rw) - 1) > .02:
                raise ValueError("Canvas mismatch. Inspect attempts/.")
            lo, hi = im.convert("RGBA").getchannel("A").getextrema()
            if (i == 0 and lo != 255) or (i and (lo != 0 or hi == 0)):
                raise ValueError(f"Invalid alpha on {name}. Inspect attempts/.")
    raw = scene / "layers/raw"
    raw.parent.mkdir(exist_ok=True)
    if raw.exists():
        raw.rmdir()  # Fails if another process added files.
    stage.rename(raw)


def run(scene, send=False, limit=1):
    scene = scene.resolve()
    names, body = build(scene)
    key = api_key()
    ratio = body["response_format"]["aspect_ratio"]
    print(f"{MODEL} | {ratio} | {len(names)} layers | key {'present' if key else 'missing'}")
    if not send:
        print("Offline check only. --send uploads source.png and layer descriptions to Google and may incur charges.")
        return
    if not key or not key.isascii() or not key.isprintable():
        raise ValueError("Configure GEMINI_API_KEY or GOOGLE_API_KEY in the agent environment.")
    n = reserve(scene, limit, MODEL)
    print(f"Request {n}/{limit}. No automatic retries.", flush=True)
    response = post(body, key)
    save(scene, names, ratio, response, n)
    print(f"Saved {len(names)} PNGs to layers/raw. Check order and edges with align.py.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path, nargs="?", help="Prepared scene. Omit for an offline key check.")
    parser.add_argument("--send", action="store_true", help="Authorize one potentially billable upload to Google.")
    parser.add_argument("--limit", type=int, default=1, help="Original scene request cap. Default 1.")
    args = parser.parse_args()
    if args.scene is None:
        if args.send:
            parser.error("Specify a prepared scene to use --send.")
        print(f"{MODEL} | key {'present' if api_key() else 'missing'} | offline, access not verified")
        sys.exit(0 if api_key() else 1)
    try:
        run(args.scene, args.send, args.limit)
    except (OSError, http.client.HTTPException):
        parser.error("File or network failure. Check scene, connection and attempts/ before retrying.")
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError):
        parser.error("Invalid scene or unexpected API response. Check plan.json and attempts/.")
    except ValueError as exc:
        parser.error(str(exc))
