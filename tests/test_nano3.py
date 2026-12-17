import base64
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import nano3


def block(image):
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return {"type": "image", "mime_type": "image/png",
            "data": base64.b64encode(buf.getvalue()).decode()}


class Nano3(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.scene = Path(tmp.name).resolve()
        self.raw = self.scene / "layers/raw"
        self.raw.mkdir(parents=True)
        self.plan = [{"name": "00_plate", "kind": "plate"},
                     {"name": "01_sun", "extract": "yellow sun"},
                     {"name": "02_boat", "extract": "sailboat"}]
        self.write_plan()
        bg = Image.new("RGB", (180, 240), "skyblue")
        self.blocks = [block(bg)]
        for x, color in [(40, "yellow"), (90, "red")]:
            layer = Image.new("RGBA", bg.size)
            layer.paste(color, (x, x, x+32, x+32))
            self.blocks.append(block(layer))
            bg.paste(layer, mask=layer)
        bg.save(self.scene / "source.png")
        env = patch.dict(os.environ, GEMINI_API_KEY="test-only-key", GOOGLE_API_KEY="")
        env.start()
        self.addCleanup(env.stop)
        transport = patch.object(nano3.http.client, "HTTPSConnection")
        self.client = transport.start()
        self.addCleanup(transport.stop)
        self.conn = self.client.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200

    def write_plan(self):
        (self.scene / "plan.json").write_text(json.dumps({"layers": self.plan}), "utf8")

    def reply(self):
        self.response.read.return_value = json.dumps({"status": "completed", "steps": [
            {"type": "thought", "content": self.blocks},
            {"type": "model_output", "content": [{"type": "text"}, *self.blocks[:1]]},
            {"type": "model_output", "content": self.blocks[1:]}]}).encode()

    def test_single_request_through_alignment(self):
        self.reply()
        log = io.StringIO()
        with redirect_stdout(log):
            nano3.run(self.scene, True)
        self.client.assert_called_once_with("generativelanguage.googleapis.com", timeout=360)
        self.conn.request.assert_called_once()
        method, path, data, headers = self.conn.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1beta/interactions"))
        self.assertEqual(headers["Api-Revision"], "2026-05-20")
        self.assertEqual(headers["x-goog-api-key"], "test-only-key")
        body = json.loads(data)
        self.assertFalse(body["store"])
        self.assertEqual(body["model"], "gemini-nano-banana-3")
        self.assertEqual(body["response_format"]["aspect_ratio"], "3:4")
        self.assertNotIn("background", body["response_format"])
        self.assertIn("sailboat", body["input"][1]["text"])
        self.assertNotIn("test-only-key", log.getvalue()+data.decode())
        for spec, image in zip(self.plan, self.blocks):
            self.assertEqual((self.raw / (spec["name"]+".png")).read_bytes(),
                             base64.b64decode(image["data"]))
        subprocess.run([sys.executable, str(SCRIPTS / "align.py"), str(self.scene), "--no-ecc", "--no-tone"],
                       check=True, stdout=subprocess.DEVNULL)
        self.assertTrue((self.scene / "layers/aligned/02_boat.png").exists())
        with self.assertRaisesRegex(ValueError, "Layers exist"):
            nano3.run(self.scene, True)
        self.conn.request.assert_called_once()

    def test_dry_run_and_no_key(self):
        nano3.run(self.scene)
        os.environ["GEMINI_API_KEY"] = ""
        with self.assertRaisesRegex(ValueError, "Configure"):
            nano3.run(self.scene, True)
        self.client.assert_not_called()
        self.assertFalse((self.scene / "attempts").exists())
        os.environ["GOOGLE_API_KEY"] = "alternate"
        self.assertEqual(nano3.api_key(), "alternate")

    def test_invalid_plans_never_upload(self):
        for layer in [{"name": "../escape"}, {"name": "01_SUN"}, {"extract": ""},
                      {"kind": "prop"}, {"raw": "wrong.png"}]:
            self.plan[2] = {"name": "boat", "extract": "boat", **layer}
            self.write_plan()
            with self.assertRaises(ValueError):
                nano3.run(self.scene, True)
        self.plan.pop()
        self.write_plan()
        with self.assertRaises(ValueError):
            nano3.run(self.scene, True)
        self.client.assert_not_called()

    def test_quota_and_request_budget(self):
        self.response.status = 429
        with self.assertRaisesRegex(ValueError, "429"):
            nano3.run(self.scene, True)
        with self.assertRaisesRegex(ValueError, "No attempts"):
            nano3.run(self.scene, True)
        self.conn.request.assert_called_once()
        self.response.read.assert_not_called()

    def test_timeout_consumes_attempt(self):
        self.conn.getresponse.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            nano3.run(self.scene, True)
        self.conn.request.assert_called_once()
        self.assertTrue((self.scene / "attempts/001.json").exists())

    def test_bad_images_stay_out_of_render(self):
        normal = self.blocks.copy()
        for last in [None, normal[0], block(Image.new("RGBA", (180, 240))),
                     block(Image.new("RGBA", (100, 100)))]:
            self.blocks = normal[:2] + ([last] if last else [])
            self.reply()
            with self.assertRaises(ValueError):
                nano3.run(self.scene, True, 4)
            self.assertFalse(any(self.raw.iterdir()))
        self.assertTrue((self.scene / "attempts/001-images/0.png").exists())
