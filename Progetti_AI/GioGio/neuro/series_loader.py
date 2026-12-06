"""Reconstruct single-frame CT series and apply linear display windows."""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Any

import numpy as np
import pydicom
from pydicom.dataset import Dataset
from pydicom.errors import InvalidDicomError

from neuro.dicom_inspector import _is_link, _raise_walk_error


_HEADER_TAGS = (
    "SeriesInstanceUID", "PatientID", "SeriesDescription", "Modality",
    "ImagePositionPatient", "ImageOrientationPatient", "InstanceNumber",
    "SliceThickness", "PixelSpacing", "Rows", "Columns", "SamplesPerPixel",
    "NumberOfFrames", "RescaleSlope", "RescaleIntercept", "RescaleType",
    "ModalityLUTSequence",
)


def _vector(dataset: Dataset, name: str, length: int) -> np.ndarray:
    value = np.asarray(getattr(dataset, name, None), dtype=np.float64)
    if value.shape != (length,) or not np.isfinite(value).all():
        raise ValueError(f"{name} must contain {length} finite numbers")
    return value


def _number(dataset: Dataset, name: str, *, positive: bool = False) -> float:
    value = getattr(dataset, name, None)
    if value is None:
        raise ValueError(f"Missing {name}")
    number = float(value)
    if not np.isfinite(number) or (positive and number <= 0):
        raise ValueError(f"Invalid {name}")
    return number


def _scan_headers(root: Path, uid: str) -> list[tuple[Path, Dataset]]:
    headers = []
    for parent, directories, filenames in os.walk(
        root, followlinks=False, onerror=_raise_walk_error
    ):
        directories[:] = [
            name for name in directories if not _is_link(Path(parent) / name)
        ]
        for name in filenames:
            path = Path(parent) / name
            if _is_link(path) or not stat.S_ISREG(path.stat().st_mode):
                continue
            try:
                dataset = pydicom.dcmread(
                    path, stop_before_pixels=True, specific_tags=_HEADER_TAGS,
                    defer_size=1024, force=False,
                )
            except InvalidDicomError:
                continue
            if str(getattr(dataset, "SeriesInstanceUID", "")) == uid:
                headers.append((path, dataset))
    return headers


def load_series_volume(
    directory: str | Path, series_instance_uid: str
) -> dict[str, Any]:
    """Return a CT volume [Z, Y, X], spacing (dz, dy, dx), and metadata.

    Sort by ascending patient Z when all positions exist; otherwise sort the
    entire series by InstanceNumber. Regular Z spacing is measured from positions,
    falling back to SliceThickness for a single slice or instance-based ordering.
    No resampling is performed. Multiframe, color, irregular geometry, missing HU
    calibration, mixed patients, and out-of-int16-range values raise ValueError.
    Fractional HU are rounded to the nearest integer (ties to even).
    """
    if not isinstance(series_instance_uid, str) or not series_instance_uid.strip():
        raise ValueError("series_instance_uid must be a non-empty string")
    root = Path(directory).absolute()
    if any(_is_link(path) for path in (root, *root.parents)):
        raise ValueError("directory and its ancestors must not be links or reparse points")
    if not root.is_dir():
        raise NotADirectoryError(str(root))
    headers = _scan_headers(root, series_instance_uid)
    if not headers:
        raise ValueError("No DICOM files found for the requested series")

    spatial = all(getattr(ds, "ImagePositionPatient", None) is not None for _, ds in headers)
    if spatial:
        headers.sort(key=lambda item: _vector(item[1], "ImagePositionPatient", 3)[2])
    else:
        headers.sort(key=lambda item: _number(item[1], "InstanceNumber"))

    reference = headers[0][1]
    patient = str(getattr(reference, "PatientID", ""))
    pixel_spacing = _vector(reference, "PixelSpacing", 2)
    if np.any(pixel_spacing <= 0):
        raise ValueError("PixelSpacing must be positive")
    orientation = (
        _vector(reference, "ImageOrientationPatient", 6)
        if getattr(reference, "ImageOrientationPatient", None) is not None else None
    )
    if orientation is not None:
        row, column = orientation[:3], orientation[3:]
        if not (
            np.isclose(np.linalg.norm(row), 1, atol=1e-4)
            and np.isclose(np.linalg.norm(column), 1, atol=1e-4)
            and np.isclose(np.dot(row, column), 0, atol=1e-4)
        ):
            raise ValueError("ImageOrientationPatient must contain orthonormal directions")
        # Z ordering alone does not reconstruct oblique or tilted acquisitions.
        if not np.allclose(np.abs(np.cross(row, column)), [0, 0, 1], atol=1e-4):
            raise ValueError("Only axial orientation is supported without resampling")

    shape = (int(reference.Rows), int(reference.Columns))
    if min(shape) <= 0:
        raise ValueError("Rows and Columns must be positive")
    for _, ds in headers:
        if getattr(ds, "Modality", None) != "CT":
            raise ValueError("HU reconstruction requires CT images")
        if str(getattr(ds, "PatientID", "")) != patient:
            raise ValueError("Series contains different PatientID values")
        if int(getattr(ds, "NumberOfFrames", 1)) != 1 or int(ds.SamplesPerPixel) != 1:
            raise ValueError("Only single-frame grayscale slices are supported")
        if (int(ds.Rows), int(ds.Columns)) != shape:
            raise ValueError("Inconsistent slice dimensions")
        if not np.allclose(_vector(ds, "PixelSpacing", 2), pixel_spacing, rtol=1e-5, atol=1e-6):
            raise ValueError("Inconsistent PixelSpacing")
        current_orientation = getattr(ds, "ImageOrientationPatient", None)
        if (orientation is None) != (current_orientation is None):
            raise ValueError("Inconsistent ImageOrientationPatient")
        if orientation is not None and not np.allclose(
            _vector(ds, "ImageOrientationPatient", 6), orientation, atol=1e-4
        ):
            raise ValueError("Inconsistent ImageOrientationPatient")
        if "ModalityLUTSequence" in ds or str(getattr(ds, "RescaleType", "HU")) != "HU":
            raise ValueError("Only linear HU calibration is supported")
        slope = _number(ds, "RescaleSlope")
        if slope == 0:
            raise ValueError("RescaleSlope cannot be zero")
        _number(ds, "RescaleIntercept")

    if spatial and len(headers) > 1:
        positions = np.array([_vector(ds, "ImagePositionPatient", 3) for _, ds in headers])
        deltas = np.diff(positions, axis=0)
        dz = float(deltas[0, 2])
        if dz <= 0 or not np.allclose(deltas[:, 2], dz, rtol=1e-4, atol=1e-4):
            raise ValueError("Duplicate or irregular slice positions")
        if not np.allclose(deltas[:, :2], 0, atol=1e-4):
            raise ValueError("Shifted slice origins require resampling")
    else:
        if not spatial:
            numbers = [_number(ds, "InstanceNumber") for _, ds in headers]
            if len(set(numbers)) != len(numbers):
                raise ValueError("Duplicate InstanceNumber values")
        dz = _number(reference, "SliceThickness", positive=True)
        if any(not np.isclose(
            _number(ds, "SliceThickness", positive=True), dz, rtol=1e-4, atol=1e-4
        ) for _, ds in headers):
            raise ValueError("Inconsistent SliceThickness")

    volume = np.empty((len(headers), *shape), dtype=np.int16)
    limits = np.iinfo(np.int16)
    for index, (path, header) in enumerate(headers):
        dataset = pydicom.dcmread(path, force=False)
        if str(getattr(dataset, "SeriesInstanceUID", "")) != series_instance_uid:
            raise ValueError("Series changed during loading")
        pixels = dataset.pixel_array
        if pixels.shape != shape:
            raise ValueError("Decoded pixels do not match slice dimensions")
        calibrated = (
            pixels.astype(np.float64) * _number(header, "RescaleSlope")
            + _number(header, "RescaleIntercept")
        )
        rounded = np.rint(calibrated)
        if not np.isfinite(rounded).all():
            raise ValueError("Calibrated HU contains non-finite values")
        if (rounded < limits.min).any() or (rounded > limits.max).any():
            raise ValueError("Calibrated HU values exceed int16 range")
        volume[index] = rounded.astype(np.int16)
        del dataset, pixels, calibrated, rounded

    return {
        "volume": volume,
        "spacing": (dz, float(pixel_spacing[0]), float(pixel_spacing[1])),
        "metadata": {
            "PatientID": patient or None,
            "SeriesInstanceUID": series_instance_uid,
            "SeriesDescription": str(getattr(reference, "SeriesDescription", "")) or None,
            "Modality": "CT",
            "ImageOrientationPatient": orientation.tolist() if orientation is not None else None,
            "ImagePositionPatient": (
                _vector(reference, "ImagePositionPatient", 3).tolist() if spatial else None
            ),
            "NumberOfSlices": len(headers),
            "sort_method": "ImagePositionPatient" if spatial else "InstanceNumber",
        },
    }


def apply_window(
    volume_hu: np.ndarray, window_center: float, window_width: float
) -> np.ndarray:
    """Map [center - width/2, center + width/2] linearly to uint8 [0, 255].

    Brain: center=40, width=80. Bone: center=500, width=2000.
    This is symmetric clipping, not DICOM VOI LUT LINEAR's half-pixel formula.
    Input is not modified; output values are rounded to the nearest integer.
    """
    center, width = float(window_center), float(window_width)
    if not np.isfinite(center) or not np.isfinite(width) or width <= 0:
        raise ValueError("Window center must be finite and width finite and positive")
    if not isinstance(volume_hu, np.ndarray) or volume_hu.dtype.kind not in "iuf":
        raise TypeError("volume_hu must be a real numeric NumPy array")
    if not np.isfinite(volume_hu).all():
        raise ValueError("volume_hu contains non-finite values")
    lower, upper = center - width / 2, center + width / 2
    if not np.isfinite(lower) or not np.isfinite(upper) or upper <= lower:
        raise ValueError("Window bounds cannot be represented")
    clipped = np.clip(volume_hu.astype(np.float64), lower, upper)
    return np.rint(((clipped - lower) / width) * 255).astype(np.uint8)

