from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from eyelids import blink_amount, blink_image, eye_regions


class Eyelids(unittest.TestCase):
    def test_wrap(self):
        m = dict(start=.97, close=.04, hold=.02, open=.08)
        self.assertAlmostEqual(blink_amount(0., m), blink_amount(1., m))
        self.assertAlmostEqual(blink_amount(.02, m), 1.)
        self.assertEqual(blink_amount(.5, m), 0.)

    def test_eye_texture_and_other_pixels(self):
        mask = np.zeros((100, 150, 4), np.uint8)
        mask[35:65, 20:63, 3] = mask[37:59, 95:128, 3] = 255
        regions = eye_regions(mask, 150, 100)
        self.assertEqual(len(regions), 2)
        image = np.full(mask.shape, 180, np.float32)
        image[mask[:,:,3]>0, :3] = 40
        closed = blink_image(image, regions, 1.)
        self.assertGreater(closed[43,40,0], 80)
        self.assertGreater(closed[43,110,0], 80)
        self.assertTrue(np.array_equal(image[:,:,3], closed[:,:,3]))
        self.assertTrue(np.array_equal(image[:15], closed[:15]))
        self.assertEqual(image[43,40,0], 40)
        self.assertTrue(np.array_equal(image, blink_image(image, regions, 0.)))

    def test_reject_invalid(self):
        with self.assertRaises(ValueError):
            blink_amount(.2, dict(close=0))
        for alpha in (0, 255):
            with self.assertRaises(ValueError):
                eye_regions(np.full((60,90,4), alpha, np.uint8), 90, 60)
