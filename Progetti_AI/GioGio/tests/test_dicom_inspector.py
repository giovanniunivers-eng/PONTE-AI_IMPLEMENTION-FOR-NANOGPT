"""Synthetic metadata tests; no patient files or external software required."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pydicom
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.errors import InvalidDicomError
from pydicom.uid import ExplicitVRLittleEndian

from neuro.dicom_inspector import METADATA_TAGS, inspect_directory


class DicomInspectorTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def touch(self, name):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        return path

    @patch("neuro.dicom_inspector.pydicom.dcmread")
    def test_metadata_only_read_and_multiframe_count(self, read):
        first = self.touch("one.dcm")
        self.touch("nested/two")
        read.return_value = SimpleNamespace(
            Modality="CT", PatientID="SYNTHETIC", SliceThickness="1.25",
            SeriesDescription="Synthetic series", SeriesInstanceUID="1.2.3",
            NumberOfFrames="3",
        )

        result = inspect_directory(self.root)

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["dicom_files"], 2)
        series = result["series"][0]
        self.assertEqual(series["NumberOfSlices"], 6)
        self.assertEqual(series["NumberOfFiles"], 2)
        self.assertEqual(series["SliceThickness"], 1.25)
        self.assertEqual(series["PatientID"], "SYNTHETIC")
        self.assertEqual(series["Modality"], "CT")
        self.assertEqual(series["SeriesDescription"], "Synthetic series")
        read.assert_any_call(
            first, stop_before_pixels=True, specific_tags=METADATA_TAGS,
            defer_size=1024, force=False,
        )
        json.dumps(result, allow_nan=False)

    @patch("neuro.dicom_inspector.pydicom.dcmread")
    def test_separates_series_and_preserves_missing_fields(self, read):
        self.touch("one.dcm")
        self.touch("two.dcm")
        read.side_effect = [
            SimpleNamespace(SeriesInstanceUID="1.2.3"),
            SimpleNamespace(SeriesInstanceUID="1.2.4"),
        ]
        result = inspect_directory(self.root)
        self.assertEqual(len(result["series"]), 2)
        for series in result["series"]:
            self.assertIsNone(series["PatientID"])
            self.assertIsNone(series["SliceThickness"])
            self.assertEqual(series["NumberOfSlices"], 1)

    @patch("neuro.dicom_inspector.pydicom.dcmread")
    def test_varying_metadata_is_not_silently_discarded(self, read):
        self.touch("one.dcm")
        self.touch("two.dcm")
        read.side_effect = [
            SimpleNamespace(SeriesInstanceUID="1.2.3", SliceThickness=1),
            SimpleNamespace(SeriesInstanceUID="1.2.3", SliceThickness=2),
        ]
        series = inspect_directory(self.root)["series"][0]
        self.assertCountEqual(series["SliceThickness"], [1.0, 2.0])

    @patch("neuro.dicom_inspector.pydicom.dcmread")
    def test_missing_uid_groups_by_directory_and_patient(self, read):
        self.touch("first/one.dcm")
        self.touch("second/two.dcm")
        read.return_value = SimpleNamespace(PatientID="SYNTHETIC")
        result = inspect_directory(self.root)
        self.assertEqual(len(result["series"]), 2)
        self.assertCountEqual(
            [series["directory"] for series in result["series"]], ["first", "second"]
        )

    @patch("neuro.dicom_inspector.pydicom.dcmread")
    def test_non_dicom_and_unreadable_files_are_reported(self, read):
        self.touch("text.txt")
        self.touch("broken.dcm")
        read.side_effect = [
            InvalidDicomError("not DICOM"),
            PermissionError("confidential text must not be copied"),
        ]
        result = inspect_directory(self.root)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["non_dicom_files"], 1)
        self.assertEqual(len(result["errors"]), 1)
        self.assertEqual(result["errors"][0]["error"], "PermissionError")
        self.assertNotIn("confidential", json.dumps(result))

    @patch("neuro.dicom_inspector.pydicom.dcmread")
    def test_invalid_frame_count_or_thickness_is_reported(self, read):
        self.touch("invalid.dcm")
        for metadata in (
            {"NumberOfFrames": "0"}, {"NumberOfFrames": "1.5"},
            {"SliceThickness": float("nan")},
        ):
            with self.subTest(metadata=metadata):
                read.return_value = SimpleNamespace(**metadata)
                result = inspect_directory(self.root)
                self.assertEqual(result["status"], "partial")
                self.assertEqual(result["dicom_files"], 0)
                self.assertEqual(result["errors"][0]["error"], "ValueError")

    def test_empty_directory_and_invalid_root(self):
        self.assertEqual(inspect_directory(self.root)["series"], [])
        with self.assertRaises(FileNotFoundError):
            inspect_directory(self.root / "missing")
        with self.assertRaises(NotADirectoryError):
            inspect_directory(self.touch("file"))

    @patch("neuro.dicom_inspector.pydicom.dcmread")
    @patch("neuro.dicom_inspector._is_link")
    def test_skips_file_links_and_directory_reparse_points(self, is_link, read):
        self.touch("linked-file.dcm")
        self.touch("junction/hidden.dcm")
        is_link.side_effect = lambda path: path.name in {"linked-file.dcm", "junction"}
        result = inspect_directory(self.root)
        self.assertEqual(result["links_skipped"], 2)
        read.assert_not_called()

    @patch("neuro.dicom_inspector._is_link", return_value=True)
    def test_rejects_linked_root(self, is_link):
        with self.assertRaises(ValueError):
            inspect_directory(self.root)

    @patch("neuro.dicom_inspector.os.walk")
    def test_enumeration_error_is_not_silenced(self, walk):
        def fail(*args, **kwargs):
            kwargs["onerror"](PermissionError("directory inaccessible"))
        walk.side_effect = fail
        with self.assertRaises(PermissionError):
            inspect_directory(self.root)

    def test_reads_real_synthetic_dicom_without_pixel_data(self):
        path = self.root / "synthetic.dcm"
        meta = FileMetaDataset()
        meta.TransferSyntaxUID = ExplicitVRLittleEndian
        dataset = FileDataset(str(path), {}, file_meta=meta, preamble=b"\0" * 128)
        dataset.Modality = "CT"
        dataset.PatientID = "SYNTHETIC"
        dataset.SeriesInstanceUID = "1.2.3.4"
        dataset.SliceThickness = "2.5"
        dataset.PixelData = b"\0" * 16
        dataset.save_as(path)

        real_read = pydicom.dcmread

        def metadata_read(*args, **kwargs):
            metadata = real_read(*args, **kwargs)
            self.assertNotIn("PixelData", metadata)
            return metadata

        with patch("neuro.dicom_inspector.pydicom.dcmread", side_effect=metadata_read):
            result = inspect_directory(self.root)

        self.assertEqual(result["dicom_files"], 1)
        self.assertEqual(result["series"][0]["SliceThickness"], 2.5)
        self.assertEqual(result["series"][0]["NumberOfSlices"], 1)


if __name__ == "__main__":
    unittest.main()
