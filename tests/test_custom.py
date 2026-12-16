import sys
from pathlib import Path
import tempfile
import unittest
import shutil
import numpy as np
import cv2

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from render import export_custom


class SceneExport(unittest.TestCase):
    def test_input_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            for shape in [(32, 31, 3), (32, 32), (32, 32, 4)]:
                with self.assertRaises(ValueError):
                    export_custom(tmp, lambda phase: np.zeros(shape, np.uint8))

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires ffmpeg")
    def test_clock_color_and_repeats(self):
        phases = []
        def draw(p):
            phases.append(p)
            im = np.zeros((64, 80, 3), np.uint8)
            x = round(40+20*np.cos(2*np.pi*p))
            y = round(32+20*np.sin(2*np.pi*p))
            cv2.circle(im, (x,y), 7, (0,0,255), -1)
            return im
        with tempfile.TemporaryDirectory() as tmp:
            result=export_custom(tmp,draw,duration=2.,fps=60)
            np.testing.assert_allclose(phases, np.arange(120)/120)
            self.assertTrue(result['pass'])
            self.assertIsNone(result['fixed_camera_p99_at_216w'])
            self.assertEqual(result['size'], [80,64])
            cap=cv2.VideoCapture(result['mp4_3x'])
            try:
                for i in range(360):
                    ok,img=cap.read()
                    self.assertTrue(ok)
                    if i%120==0:
                        self.assertGreater(int(img[32,60,2]),220)
                        self.assertLess(int(img[32,60,0]),32)
                self.assertFalse(cap.grab())
            finally:
                cap.release()
