import hashlib
import sys
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from motion_photo import read_video, export_photo
from render import export_custom


class MotionPhotoTest(unittest.TestCase):
    def test_reject_plain_jpeg(self):
        with self.assertRaises(ValueError):
            read_video(b"\xff\xd8\xff\xd9")

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires ffmpeg")
    def test_custom_export_and_corruption(self):
        def draw(p):
            img = np.zeros((72, 96, 3), np.uint8)
            x = round(48 + 22 * np.cos(2 * np.pi * p))
            y = round(36 + 22 * np.sin(2 * np.pi * p))
            cv2.circle(img, (x, y), 9, (30, 130, 245), -1)
            return img

        with tempfile.TemporaryDirectory() as tmp:
            audit = export_custom(tmp, draw, duration=2, motion_photo=True)
            photo = audit["motion_photo"]
            folder = Path(tmp) / "output"
            jpeg = folder / photo["file"]
            with Image.open(jpeg) as img:
                self.assertEqual(img.size, (96, 72))
            raw = jpeg.read_bytes()
            with zipfile.ZipFile(folder / photo["zip"]) as z:
                self.assertEqual(z.read(jpeg.name), raw)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), photo["sha256"])
            self.assertTrue(photo["seam"]["pass"])
            self.assertEqual(photo["frames"], 120)
            self.assertEqual(read_video(raw)[4:8], b"ftyp")
            offset = raw.index(b'MicroVideoOffset="') + len(b'MicroVideoOffset="')
            for broken in (raw[:-10], raw[:offset] + b'0' + raw[offset+1:]):
                with self.assertRaises(ValueError):
                    read_video(broken)
            with self.assertRaises(ValueError):
                export_photo(Path(audit["mp4_3x"]), folder / "wrong")
