import unittest
import numpy as np
from neuro.flair_processor import FLAIRVolumeProcessor

class TestFLAIRProcessor(unittest.TestCase):
    def test_flair_pipeline(self):
        vol = np.full((30, 120, 120), 400.0, dtype=np.float32)
        vol[10:20, 50:70, 50:70] = 30.0   # Ventricoli ipointensi FLAIR
        vol[8:12, 45:50, 50:70] = 950.0    # Iperintensita periventricolare (WMH)
        proc = FLAIRVolumeProcessor(vol, spacing=(4.0, 1.0, 1.0))
        metrics = proc.segment_structures()
        self.assertGreater(metrics["ventricle_volume_cm3"], 0.0)
        self.assertGreater(metrics["wmh_hyperintensity_volume_cm3"], 0.0)

if __name__ == '__main__':
    unittest.main()
