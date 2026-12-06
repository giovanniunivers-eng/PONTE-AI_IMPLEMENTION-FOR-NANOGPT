import unittest
import numpy as np
from neuro.mpr_reconstructor import MPRReconstructor, WINDOW_PRESETS

class TestMPRReconstructor(unittest.TestCase):
    def setUp(self):
        self.volume = np.zeros((185, 512, 512), dtype=np.int16)
        # Sfera di test centrata (simulazione lesione ipodensa/iperdensa)
        self.volume[80:110, 230:280, 230:280] = 80
        self.reconstructor = MPRReconstructor(self.volume, spacing=(0.625, 0.338, 0.338))

    def test_dimensions(self):
        ax = self.reconstructor.get_axial(92)
        cor = self.reconstructor.get_coronal(256)
        sag = self.reconstructor.get_sagittal(256)
        self.assertEqual(ax.shape, (512, 512))
        self.assertEqual(cor.shape, (342, 512))
        self.assertEqual(sag.shape, (342, 512))

    def test_windowing_ranges(self):
        cor = self.reconstructor.get_coronal(256)
        win_brain = self.reconstructor.apply_preset(cor, 'brain')
        win_bone = self.reconstructor.apply_preset(cor, 'bone')
        self.assertEqual(win_brain.dtype, np.uint8)
        self.assertEqual(win_bone.dtype, np.uint8)
        self.assertTrue(0 <= win_brain.min() <= win_brain.max() <= 255)

if __name__ == '__main__':
    unittest.main()
