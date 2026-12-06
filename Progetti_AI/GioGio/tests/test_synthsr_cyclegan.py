import unittest
import tempfile
from pathlib import Path
from neuro.synthsr_cyclegan_video import SynthSRAndCycleGANPipeline, DEFAULT_5_CANDIDATES


class TestSynthSRCycleGAN(unittest.TestCase):
  def test_5_candidates_synthesis_and_audit(self):
    with tempfile.TemporaryDirectory() as td:
      pipe = SynthSRAndCycleGANPipeline(workspace_dir=Path(td) / "vol", out_dir=Path(td) / "out")
      summary = pipe.run_all_candidates(candidates=DEFAULT_5_CANDIDATES, export_videos=False)
      self.assertEqual(len(summary["candidates"]), 5)
      self.assertTrue(Path(summary["comparison_plate"]).exists())
      for c in summary["candidates"]:
        self.assertGreater(c["lesion_preservation_dice"], 0.5)
        self.assertIn("clinical_verdict", c)
