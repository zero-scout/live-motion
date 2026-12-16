from pathlib import Path
import sys
import unittest
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from zero_v4 import ZeroV4, inverse_map
from render import LayerAsset, composite_frame


def layer(name, depth, kind="cutout", close=False):
    pixels = np.zeros((180, 240, 4), np.uint8)
    if close or kind == "plate":
        pixels[:] = 255
    else:
        pixels[70:100, 90:150] = 255
    return LayerAsset(dict(name=name, depth=depth, kind=kind), pixels, 240, 180)


class CameraTest(unittest.TestCase):
    def setUp(self):
        self.layers = [layer("sky", .21, "plate"), layer("hero", 1),
                       layer("hand", 1), layer("grass", 2.10)]
        self.cam = ZeroV4(self.layers, 240, 180, {"focus":"hero"}, 120)

    def test_projection_and_wrap(self):
        def coord(l, phase):
            p = self.cam.matrix(l, phase) @ np.array([120, 90, 1])
            return p[0] / p[2]
        for l in self.layers:
            np.testing.assert_array_equal(self.cam.matrix(l, 0), self.cam.matrix(l, 1))
        far, hero, hand, near = [coord(l, .45)-coord(l, 0) for l in self.layers]
        self.assertLess(far, 0)
        self.assertGreater(near, 0)
        self.assertEqual(hero, hand)
        self.assertLess(abs(hero), min(-far, near)/3)

    def test_fit_protects_painted_edges(self):
        for i in range(120):
            m = self.cam.matrix(self.layers[0], i/120)
            p = m @ np.array([[0,239,0,239], [0,0,179,179], [1]*4])
            x, y = p[:2] / p[2]
            self.assertTrue(x.min() >= 1 and x.max() <= 238 and y.min() >= 1 and y.max() <= 178)
        for phase in (0., .25, .5, .75):
            frame = composite_frame(self.layers, 240, 180, 0, 0, 1, phase, 2*phase, camera=self.cam)
            self.assertEqual(frame.min(), 255)

    def test_adaptation(self):
        close = [layer("bg", -10, "plate"), layer("face", 1, close=True)]
        cam = ZeroV4(close, 240, 180, {"focus":"face"}, 120)
        self.assertLess(cam.strength, self.cam.strength)
        self.assertAlmostEqual(cam.depths["bg"], .21)
        for layers, cfg in [(close, {"focus":"missing"}), (close[1:], {"focus":"face"}),
                            (close, {"focus":"face","strength":0})]:
            with self.assertRaises(ValueError):
                ZeroV4(layers, 240, 180, cfg, 120)

    def test_cloud_reference(self):
        # A single output ray from the approved 864 x 1152 camera, independent formula.
        from math import sin, cos, radians
        for t in np.arange(120) * (2*np.pi/120):
            a = t - 1.19
            dx, dy = 39*sin(a), 13*sin(2*a+.31)+3*sin(a)
            pitch = radians(-.44*cos(t-.17))
            zoom = 1.043+.004*cos(t-.35)
            x = ((534-431.5)/zoom-dx+5*sin(a+.36)+4)/940
            y = ((560-575.5)/zoom-dy)/940
            z = cos(pitch)+y*sin(pitch)
            for d in (.21, 1., 2.10):
                p = inverse_map(864,1152,864,1152,t/(2*np.pi),d,1.043,1.) @ [534,560,1]
                np.testing.assert_allclose(p[:2]/p[2], [431.5+940*x/z+d*dx,
                    575.5+940*(y*cos(pitch)-sin(pitch))/z+d*dy], atol=1e-6)
