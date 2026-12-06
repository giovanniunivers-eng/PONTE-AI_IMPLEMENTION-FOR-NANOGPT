import unittest
from unittest.mock import MagicMock
from pathlib import Path
import tempfile
from neuro.drive_sync import MedicalDriveSync


class TestMedicalDriveSync(unittest.TestCase):
    def test_folder_and_upload_mocked(self):
        sync = MedicalDriveSync(secrets_file="nonexistent.json", token_file="nonexistent_token.json")
        mock_svc = MagicMock()
        mock_svc.about().get().execute.return_value = {
            "user": {"emailAddress": "natalizio.phd@www.giovanninatalizio.it"},
            "storageQuota": {"limit": str(10 * (1024 ** 4)), "usage": str(2 * (1024 ** 3))},
        }
        mock_svc.files().list().execute.return_value = {"files": []}
        mock_svc.files().create().execute.return_value = {"id": "folder_123"}
        sync.service = mock_svc

        info = sync.get_enterprise_storage_info()
        self.assertEqual(info["email"], "natalizio.phd@www.giovanninatalizio.it")
        self.assertEqual(info["limit_tb"], 10.0)
        fid = sync.get_or_create_folder("GioGio_Neuro_AI_10TB")
        self.assertEqual(fid, "folder_123")
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "sample.nii.gz"
            f.write_bytes(b"NIFTI_DATA")
            self.assertEqual(sync.upload_file(f, folder_id=fid), "folder_123")
