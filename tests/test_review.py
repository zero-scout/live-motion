from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from align import lighting_deltas
from reserve import reserve


class Review(unittest.TestCase):
    def test_failed_attempt_is_not_refunded(self):
        with tempfile.TemporaryDirectory() as tmp:
            scene = Path(tmp)
            for n in range(1, 7):
                self.assertEqual(reserve(scene, 6, "same-layer"), n)
            with self.assertRaises(ValueError):
                reserve(scene, 6, "retry")
            with self.assertRaises(ValueError):
                reserve(scene, 7, "retry")
            self.assertEqual(len(list((scene / "attempts").glob("*.json"))), 6)

    def test_shadow_loss_is_local(self):
        original = np.full((80, 60, 3), 150, np.uint8)
        original[50:54, 10:15] = 30
        merged = np.full_like(original, 150)
        result = lighting_deltas(original, merged, {"shadow":[10,50,15,54], "sky":[0,0,60,40]})
        self.assertEqual(result["shadow"]["mean_luma_delta"], 120)
        self.assertEqual(result["sky"]["mean_abs_luma_delta"], 0)
        with self.assertRaises(ValueError):
            lighting_deltas(original, merged, {"wrong":[0,0,61,40]})
