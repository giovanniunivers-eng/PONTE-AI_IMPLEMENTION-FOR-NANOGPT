import unittest
import numpy as np
from neuro.ventricle_segmenter import VentricleSegmenter

class TestVentricleSegmenter(unittest.TestCase):
    def setUp(self):
        self.vol = np.full((100, 200, 200), 35, dtype=np.int16)
        self.vol[35:65, 80:120, 85:115] = 10
        self.vol[5:10, 5:10, 5:10] = 10
        self.spacing = (0.625, 0.338, 0.338)
        self.segmenter = VentricleSegmenter(self.vol, spacing=self.spacing, hu_range=(0.0, 18.0))

    def test_segmentation_volume(self):
        mask = self.segmenter.segment(min_vol_cm3=0.5, max_vol_cm3=50.0)
        self.assertEqual(mask.shape, self.vol.shape)
        self.assertTrue(mask.dtype == bool)
        metrics = self.segmenter.metrics
        self.assertGreater(metrics["ventricle_volume_cm3"], 0.0)
        self.assertGreater(metrics["voxel_count"], 0)
        self.assertAlmostEqual(metrics["hu_mean"], 10.0, delta=1.0)

if __name__ == '__main__':
    unittest.main()
