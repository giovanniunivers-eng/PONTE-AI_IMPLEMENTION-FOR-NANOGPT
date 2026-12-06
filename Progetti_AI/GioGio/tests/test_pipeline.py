import unittest
import numpy as np
from pathlib import Path
from neuro.pipeline import NeuroPipeline

class TestPipeline(unittest.TestCase):
    def test_pipeline_execution(self):
        vol = np.full((120, 256, 256), 35, dtype=np.int16)
        vol[40:80, 100:156, 100:156] = 12
        pipeline = NeuroPipeline(vol, spacing=(0.625, 0.338, 0.338))
        report = pipeline.run("anteprime/test_run")
        self.assertIn("metrics", report)
        self.assertGreater(report["metrics"]["ventricle_volume_cm3"], 0.0)
        self.assertTrue(Path("anteprime/test_run/mpr_ventricle_triptych.png").exists())
        self.assertTrue(Path("anteprime/test_run/diagnostic_report.json").exists())

if __name__ == "__main__":
    unittest.main()
