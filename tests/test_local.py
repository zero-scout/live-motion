from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from environment import protect_plate, gust, ear_flick, ripples
from eyelids import eye_regions, gaze_image
from render import composite_frame, LayerAsset


class LocalMotion(unittest.TestCase):
    def test_protect_plate_excludes_silhouette(self):
        plate = np.zeros((64, 80, 4), 'f')
        source = np.full((64, 80, 3), 154, 'uint8')
        actor = plate.copy()
        actor[20:32, 30:40, 3] = 120
        region = np.ones((64, 80), 'f')
        region[:5] = 0
        protect_plate(plate, source, [actor], region, 3)
        self.assertEqual(plate[40, 53, 0], 154)
        self.assertFalse(plate[20:32, 28:42].any())
        self.assertFalse(plate[..., 3].any())
        self.assertFalse(plate[:5].any())

    def test_rain_repeats_and_stays_in_bounds(self):
        a = np.full((130, 128, 4), 100., 'f')
        m = dict(box=[0, .5, 1, 1], seed=79)
        mask = np.ones(a.shape[:2], 'f')
        mask[:65] = 0
        frame = ripples(a, 0., m, mask)
        np.testing.assert_array_equal(frame, ripples(a, 1., m, mask))
        np.testing.assert_array_equal(frame[:65], a[:65])
        np.testing.assert_array_equal(frame[..., 3], a[..., 3])
        self.assertGreater(np.max(np.abs(frame-a)), 1.)
        self.assertTrue((a == 100).all())

    def test_gaze_preserves_face_and_alpha(self):
        mask = np.zeros((120, 160, 4), 'uint8')
        mask[25:60, 20:70, 3] = mask[30:67, 86:132, 3] = 255
        regions = eye_regions(mask, 160, 120)
        face = np.arange(160, dtype='f')[None,:,None] * np.ones(mask.shape, 'f')
        moved = gaze_image(face, regions, .25, {})
        for x in [41, 112]:
            self.assertLess(moved[43,x,0], face[43,x,0])
        np.testing.assert_array_equal(moved[mask[...,3]==0],face[mask[...,3]==0])
        np.testing.assert_array_equal(face[...,3], moved[...,3])
        np.testing.assert_array_equal(gaze_image(face, regions, .8, {}), face)

    def test_delayed_wind_and_single_flick(self):
        wind = dict(peak=.95)
        self.assertAlmostEqual(gust(.95, wind, 0.), gust(.05, wind, .1))
        self.assertGreater(gust(.95, wind, 0.), gust(.45, wind, 0.))
        m = dict(start=.95, duration=.2)
        self.assertAlmostEqual(ear_flick(0., m), ear_flick(1., m))
        self.assertLess(ear_flick(.09, m), 0.)
        self.assertEqual(ear_flick(.3, m), 0.)

    def test_missing_local_region_is_rejected(self):
        image = np.zeros((60, 90, 4), 'uint8')
        for action in ("ear_flick", "light_pool", "ripples"):
            with self.assertRaisesRegex(ValueError, "box"):
                LayerAsset(dict(name='layer', motions=[dict(type=action)]), image, 90, 60)

    def test_light_pool_is_local(self):
        image = np.full((60, 90, 4), 140, 'uint8')
        light = dict(type="light_pool", box=[.2,.1,.8,.9], amp=.2)
        actor = LayerAsset(dict(name='plate', motions=[light]), image, 90, 60)
        lit, _ = actor.render_local(.25, 0)
        self.assertGreater(lit[30,45,0], 160)
        np.testing.assert_array_equal(lit[:,0], image[:,0])
        np.testing.assert_array_equal(actor.rgba, image)

    def test_fixed_preview_excludes_camera_and_particles(self):
        image = np.zeros((48, 64, 4), 'uint8')
        image[:,25:40,:] = 255
        actor = LayerAsset(dict(name='still'), image, 64, 48)
        a, b = (np.zeros((24, 32, 3), 'f') for _ in range(2))
        one = composite_frame([actor], 64,48,0,0,1,0.,0.,local_preview=a)
        two = composite_frame([actor], 64,48,8,3,1.1,.3,.75,
                              particles=dict(kind='rain'), local_preview=b)
        self.assertTrue(a.any())
        np.testing.assert_array_equal(a,b)
        self.assertFalse(np.array_equal(one,two))
