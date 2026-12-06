import unittest
import tempfile
from pathlib import Path
from neuro.flair_processor import FLAIRVolumeProcessor
from neuro.mri_atlas_renderer import build_clinical_15t_flair_phantom, MRIAtlasRenderer


class TestMRIAtlasRenderer(unittest.TestCase):
    def test_15t_atlas_render(self):
        proc = FLAIRVolumeProcessor(
            build_clinical_15t_flair_phantom(shape=(36, 120, 120)),
            spacing=(3.0, 1.0, 1.0),
        )
        metrics = proc.segment_structures()
        self.assertGreater(metrics["ventricle_volume_cm3"], 0.0)
        self.assertGreater(metrics["wmh_hyperintensity_volume_cm3"], 0.0)
        with tempfile.TemporaryDirectory() as td:
            out = MRIAtlasRenderer(td).render_all(proc)
            self.assertTrue(Path(out["heatmap_path"]).exists())
            self.assertTrue(Path(out["progression_path"]).exists())


if __name__ == "__main__":
    unittest.main()
