"""Volume and display tests using only synthetic CT data and mocked decoding."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pydicom
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, generate_uid

from neuro.series_loader import apply_window, load_series_volume


class SeriesLoaderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.uid = generate_uid()

    def write_slice(
        self, name, *, z=0, instance=1, pixels=None, slope=1, intercept=-1024,
        uid=None, omit=(), **attributes,
    ):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        meta = FileMetaDataset()
        meta.TransferSyntaxUID = ExplicitVRLittleEndian
        meta.MediaStorageSOPClassUID = CTImageStorage
        meta.MediaStorageSOPInstanceUID = generate_uid()
        ds = FileDataset(str(path), {}, file_meta=meta, preamble=b"\0" * 128)
        ds.SOPClassUID = meta.MediaStorageSOPClassUID
        ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
        ds.Modality = "CT"
        ds.PatientID = "SYNTHETIC"
        ds.SeriesInstanceUID = uid or self.uid
        ds.SeriesDescription = "Synthetic CT"
        ds.ImagePositionPatient = [0, 0, z]
        ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
        ds.InstanceNumber = instance
        ds.PixelSpacing = [0.7, 0.4]
        ds.SliceThickness = 2
        ds.RescaleSlope = slope
        ds.RescaleIntercept = intercept
        ds.RescaleType = "HU"
        array = np.asarray(pixels if pixels is not None else [[10, 20], [30, 40]], dtype="<i2")
        ds.Rows, ds.Columns = array.shape
        ds.SamplesPerPixel = 1
        ds.PhotometricInterpretation = "MONOCHROME2"
        ds.BitsAllocated = 16
        ds.BitsStored = 16
        ds.HighBit = 15
        ds.PixelRepresentation = 1
        ds.PixelData = array.tobytes()
        for field, value in attributes.items():
            setattr(ds, field, value)
        for field in omit:
            delattr(ds, field)
        ds.save_as(path, enforce_file_format=True)
        return path

    def test_orders_by_patient_z_calibrates_per_slice_and_filters_uid(self):
        self.write_slice("first-name.dcm", z=4, instance=1, slope=2, intercept=-100)
        self.write_slice("nested/last-name", z=0, instance=9, slope=1, intercept=-50)
        self.write_slice("middle.dcm", z=2, instance=5, slope=0.5, intercept=-10)
        excluded = self.write_slice("other-series.dcm", uid=generate_uid())
        (self.root / "readme.txt").write_text("Not a DICOM", encoding="utf-8")
        real_read = pydicom.dcmread

        def guarded_read(path, **kwargs):
            if Path(path) == excluded:
                self.assertTrue(kwargs["stop_before_pixels"])
            return real_read(path, **kwargs)

        with patch("neuro.series_loader.pydicom.dcmread", side_effect=guarded_read):
            result = load_series_volume(self.root, self.uid)

        raw = np.array([[10, 20], [30, 40]])
        expected = np.stack([raw - 50, raw * 0.5 - 10, raw * 2 - 100]).astype(np.int16)
        np.testing.assert_array_equal(result["volume"], expected)
        self.assertEqual(result["volume"].dtype, np.int16)
        self.assertEqual(result["volume"].shape, (3, 2, 2))
        self.assertEqual(result["spacing"], (2.0, 0.7, 0.4))
        self.assertEqual(result["metadata"]["PatientID"], "SYNTHETIC")
        self.assertEqual(result["metadata"]["SeriesInstanceUID"], self.uid)
        self.assertEqual(result["metadata"]["ImageOrientationPatient"], [1, 0, 0, 0, 1, 0])
        self.assertEqual(result["metadata"]["sort_method"], "ImagePositionPatient")

    def test_missing_position_uses_instance_number_for_entire_series(self):
        self.write_slice("one.dcm", z=-10, instance=2, pixels=[[2]])
        self.write_slice("two.dcm", instance=1, pixels=[[1]], omit=("ImagePositionPatient",))
        result = load_series_volume(self.root, self.uid)
        np.testing.assert_array_equal(result["volume"][:, 0, 0], [-1023, -1022])
        self.assertEqual(result["spacing"], (2.0, 0.7, 0.4))
        self.assertEqual(result["metadata"]["sort_method"], "InstanceNumber")

    def test_single_slice_and_fractional_hu_rounding(self):
        self.write_slice("one.dcm", pixels=[[-3, -1, 1, 3]], slope=0.5, intercept=0)
        result = load_series_volume(self.root, self.uid)
        np.testing.assert_array_equal(result["volume"], [[[-2, 0, 0, 2]]])
        self.assertEqual(result["spacing"][0], 2.0)

    def test_pixel_decoder_can_be_mocked_without_external_software(self):
        self.write_slice("one.dcm", slope=2, intercept=-20)
        with patch.object(
            pydicom.dataset.Dataset, "pixel_array",
            new_callable=unittest.mock.PropertyMock,
            return_value=np.full((2, 2), 8, dtype=np.int16),
        ):
            result = load_series_volume(self.root, self.uid)
        np.testing.assert_array_equal(result["volume"], np.full((1, 2, 2), -4))

    def test_missing_series_and_invalid_inputs_raise(self):
        with self.assertRaisesRegex(ValueError, "No DICOM"):
            load_series_volume(self.root, self.uid)
        with self.assertRaises(ValueError):
            load_series_volume(self.root, "")
        with self.assertRaises(FileNotFoundError):
            load_series_volume(self.root / "missing", self.uid)

    def test_duplicate_and_irregular_z_positions_raise(self):
        for positions in ([0, 0, 2], [0, 2, 5]):
            with self.subTest(positions=positions):
                for i, z in enumerate(positions):
                    self.write_slice(f"{i}.dcm", z=z)
                with self.assertRaisesRegex(ValueError, "positions"):
                    load_series_volume(self.root, self.uid)

    def test_invalid_or_inconsistent_geometry_raises(self):
        self.write_slice("reference.dcm", z=0)
        cases = [
            {"PixelSpacing": [0.8, 0.4]},
            {"pixels": [[1]]},
            {"ImageOrientationPatient": [0, 1, 0, -1, 0, 0]},
            {"ImagePositionPatient": [1, 0, 2]},
            {"PatientID": "DIFFERENT-SYNTHETIC"},
        ]
        for attributes in cases:
            with self.subTest(attributes=attributes):
                self.write_slice("second.dcm", z=2, **attributes)
                with self.assertRaises(ValueError):
                    load_series_volume(self.root, self.uid)

    def test_unsupported_images_and_missing_calibration_raise(self):
        cases = [
            {"Modality": "MR"},
            {"NumberOfFrames": 2},
            {"SamplesPerPixel": 3},
            {"RescaleType": "OTHER"},
            {"slope": 0},
            {"omit": ("RescaleSlope",)},
            {"omit": ("RescaleIntercept",)},
            {"PixelSpacing": [0, 1]},
            {"ImageOrientationPatient": [1, 0, 0, 0, 0, 1]},
        ]
        for attributes in cases:
            with self.subTest(attributes=attributes):
                self.write_slice("one.dcm", **attributes)
                with self.assertRaises(ValueError):
                    load_series_volume(self.root, self.uid)

    def test_int16_overflow_is_not_wrapped_or_clipped(self):
        self.write_slice("one.dcm", pixels=[[32767]], slope=2, intercept=0)
        with self.assertRaisesRegex(ValueError, "int16"):
            load_series_volume(self.root, self.uid)

    def test_duplicate_instance_numbers_and_missing_fallback_spacing_raise(self):
        self.write_slice("one.dcm", omit=("ImagePositionPatient",))
        self.write_slice("two.dcm", omit=("ImagePositionPatient",))
        with self.assertRaisesRegex(ValueError, "Duplicate InstanceNumber"):
            load_series_volume(self.root, self.uid)
        self.write_slice("two.dcm", instance=2, omit=("ImagePositionPatient", "SliceThickness"))
        with self.assertRaisesRegex(ValueError, "SliceThickness"):
            load_series_volume(self.root, self.uid)

    def test_decode_errors_propagate(self):
        self.write_slice("one.dcm")
        with patch.object(
            pydicom.dataset.Dataset, "pixel_array",
            new_callable=unittest.mock.PropertyMock,
            side_effect=RuntimeError("Decoder unavailable"),
        ):
            with self.assertRaisesRegex(RuntimeError, "Decoder unavailable"):
                load_series_volume(self.root, self.uid)

    @patch("neuro.series_loader._is_link")
    def test_linked_files_are_not_loaded(self, is_link):
        self.write_slice("link.dcm")
        is_link.side_effect = lambda path: path.name == "link.dcm"
        with self.assertRaisesRegex(ValueError, "No DICOM"):
            load_series_volume(self.root, self.uid)


class WindowTests(unittest.TestCase):
    def test_brain_window_clips_and_normalizes_without_mutation(self):
        volume = np.array([[[-1024, 0, 20, 40, 60, 80, 2000]]], dtype=np.int16)
        before = volume.copy()
        result = apply_window(volume, 40, 80)
        np.testing.assert_array_equal(result, [[[0, 0, 64, 128, 191, 255, 255]]])
        np.testing.assert_array_equal(volume, before)
        self.assertEqual(result.dtype, np.uint8)
        self.assertEqual(result.shape, volume.shape)

    def test_bone_window(self):
        volume = np.array([[[-1000, -500, 0, 500, 1000, 1500, 3000]]])
        np.testing.assert_array_equal(
            apply_window(volume, 500, 2000), [[[0, 0, 64, 128, 191, 255, 255]]]
        )

    def test_invalid_windows_and_nonfinite_data_raise(self):
        volume = np.zeros((1, 2, 2), dtype=np.int16)
        for center, width in [(40, 0), (40, -1), (np.nan, 80), (40, np.inf)]:
            with self.subTest(center=center, width=width):
                with self.assertRaises(ValueError):
                    apply_window(volume, center, width)
        with self.assertRaises(ValueError):
            apply_window(np.array([np.nan]), 40, 80)
        with self.assertRaises(TypeError):
            apply_window(np.array(["not numeric"]), 40, 80)


if __name__ == "__main__":
    unittest.main()
