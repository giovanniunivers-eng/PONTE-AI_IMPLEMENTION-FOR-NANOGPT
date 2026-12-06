"""Metadata-only DICOM inspection. Patient identifiers in results are not anonymized."""

from __future__ import annotations

import math
import os
import stat
from pathlib import Path
from typing import Any

import pydicom
from pydicom.errors import InvalidDicomError


METADATA_TAGS = (
    "Modality", "PatientID", "SliceThickness", "SeriesDescription",
    "SeriesInstanceUID", "NumberOfFrames",
)


def _is_link(path: Path) -> bool:
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & 0x400
    )


def _raise_walk_error(error: OSError) -> None:
    raise error


def inspect_directory(directory: str | Path) -> dict[str, Any]:
    """Scan a stable local directory recursively without following links/reparse points.

    Files are read individually, without pixel decoding. Missing values are None;
    varying metadata within a series becomes a list of distinct values. Without a
    SeriesInstanceUID, files are grouped by parent directory and PatientID.
    NumberOfSlices counts frames (one per single-frame instance), not distinct
    anatomical positions. Non-DICOM files are counted separately from read errors.
    Filesystem enumeration failures raise OSError instead of returning partial success.
    """
    root = Path(directory).absolute()
    if any(_is_link(path) for path in (root, *root.parents)):
        raise ValueError("directory and its ancestors must not be links or reparse points")
    if not root.is_dir():
        raise NotADirectoryError(str(root))

    groups: dict[tuple[str, str, str | None], dict[str, Any]] = {}
    summary: dict[str, Any] = {
        "status": "success",
        "files_scanned": 0,
        "dicom_files": 0,
        "non_dicom_files": 0,
        "links_skipped": 0,
        "series": [],
        "errors": [],
    }
    for parent, directories, filenames in os.walk(
        root, followlinks=False, onerror=_raise_walk_error
    ):
        for name in directories[:]:
            if _is_link(Path(parent) / name):
                directories.remove(name)
                summary["links_skipped"] += 1
        for name in filenames:
            path = Path(parent) / name
            if _is_link(path):
                summary["links_skipped"] += 1
                continue
            if not stat.S_ISREG(path.stat().st_mode):
                continue
            summary["files_scanned"] += 1
            try:
                dataset = pydicom.dcmread(
                    path, stop_before_pixels=True, specific_tags=METADATA_TAGS,
                    defer_size=1024, force=False,
                )
                metadata: dict[str, Any] = {}
                for field in ("Modality", "PatientID", "SeriesDescription"):
                    value = getattr(dataset, field, None)
                    metadata[field] = str(value) if value not in (None, "") else None
                thickness = getattr(dataset, "SliceThickness", None)
                metadata["SliceThickness"] = (
                    float(thickness) if thickness not in (None, "") else None
                )
                if metadata["SliceThickness"] is not None and (
                    not math.isfinite(metadata["SliceThickness"])
                    or metadata["SliceThickness"] <= 0
                ):
                    raise ValueError("invalid SliceThickness")
                raw_frames = getattr(dataset, "NumberOfFrames", None)
                frames = int(str(raw_frames)) if raw_frames not in (None, "") else 1
                if frames < 1:
                    raise ValueError("invalid NumberOfFrames")
                uid = str(getattr(dataset, "SeriesInstanceUID", "") or "")
            except InvalidDicomError:
                summary["non_dicom_files"] += 1
                continue
            except (OSError, EOFError, ValueError, TypeError) as exc:
                # Do not copy exception text: it can contain patient metadata.
                summary["errors"].append({
                    "file": str(path.relative_to(root)),
                    "error": type(exc).__name__,
                })
                summary["status"] = "partial"
                continue

            key = (uid, "" if uid else str(path.parent.relative_to(root)), metadata["PatientID"])
            if key not in groups:
                groups[key] = {
                    "SeriesInstanceUID": uid or None,
                    "directory": key[1] if not uid else None,
                    "NumberOfSlices": 0,
                    "NumberOfFiles": 0,
                    "_values": {field: [] for field in metadata},
                }
            group = groups[key]
            group["NumberOfSlices"] += frames
            group["NumberOfFiles"] += 1
            for field, value in metadata.items():
                if value not in group["_values"][field]:
                    group["_values"][field].append(value)
            summary["dicom_files"] += 1

    for group in groups.values():
        for field, values in group.pop("_values").items():
            group[field] = values[0] if len(values) == 1 else values
        summary["series"].append(group)
    return summary
