from __future__ import annotations
from pathlib import Path
from typing import Dict, Any, List, Optional

try:
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
except ImportError:
    Credentials = None
    InstalledAppFlow = None
    Request = None
    build = None
    MediaFileUpload = None

SCOPES = ["https://www.googleapis.com/auth/drive.file"]


class MedicalDriveSync:
    """Gestisce OAuth2 e sincronizzazione NIfTI/video/dossier sul Drive Enterprise (10 TB)."""

    def __init__(self, secrets_file: str | Path = "client_secret.json", token_file: str | Path = "token.json"):
        self.secrets_file = Path(secrets_file)
        self.token_file = Path(token_file)
        self.creds = None
        self.service = None

    def authenticate(self) -> bool:
        if not self.secrets_file.exists():
            print(f"[!] File {self.secrets_file} mancante.")
            return False
        if self.token_file.exists():
            self.creds = Credentials.from_authorized_user_file(str(self.token_file), SCOPES)
        if not self.creds or not self.creds.valid:
            if self.creds and self.creds.expired and self.creds.refresh_token:
                self.creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(str(self.secrets_file), SCOPES)
                self.creds = flow.run_local_server(port=0)
            self.token_file.write_text(self.creds.to_json(), encoding="utf-8")
        self.service = build("drive", "v3", credentials=self.creds)
        return True

    def get_enterprise_storage_info(self) -> Dict[str, Any]:
        if not self.service and not self.authenticate():
            return {}
        about = self.service.about().get(fields="user(emailAddress,displayName),storageQuota").execute()
        quota = about.get("storageQuota", {})
        limit_b = int(quota.get("limit", 0))
        usage_b = int(quota.get("usage", 0))
        return {
            "email": about.get("user", {}).get("emailAddress", "unknown"),
            "limit_tb": round(limit_b / (1024 ** 4), 2) if limit_b else "Unlimited",
            "used_gb": round(usage_b / (1024 ** 3), 2),
        }

    def get_or_create_folder(self, folder_name: str = "GioGio_Neuro_AI_10TB") -> Optional[str]:
        if not self.service and not self.authenticate():
            return None
        q = f"name='{folder_name}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
        files = self.service.files().list(q=q, spaces="drive", fields="files(id, name)").execute().get("files", [])
        if files:
            return files[0]["id"]
        folder = self.service.files().create(
            body={"name": folder_name, "mimeType": "application/vnd.google-apps.folder"}, fields="id"
        ).execute()
        return folder.get("id")

    def upload_file(self, file_path: Path, folder_id: Optional[str] = None) -> Optional[str]:
        if not file_path.exists() or not file_path.is_file():
            return None
        if not self.service and not self.authenticate():
            return None
        q = f"name='{file_path.name}' and trashed=false" + (f" and '{folder_id}' in parents" if folder_id else "")
        existing = self.service.files().list(q=q, spaces="drive", fields="files(id)").execute().get("files", [])
        media = MediaFileUpload(str(file_path), resumable=True)
        try:
            if existing:
                fid = existing[0]["id"]
                self.service.files().update(fileId=fid, media_body=media).execute()
                return fid
            meta: Dict[str, Any] = {"name": file_path.name}
            if folder_id:
                meta["parents"] = [folder_id]
            return self.service.files().create(body=meta, media_body=media, fields="id").execute().get("id")
        finally:
            if hasattr(media, "stream") and media.stream() is not None:
                media.stream().close()

    def sync_clinical_bundle(self, folder_name: str = "GioGio_Neuro_AI_10TB") -> Dict[str, Any]:
        if not self.authenticate():
            raise RuntimeError("Autenticazione Google Drive Enterprise non completata.")
        info = self.get_enterprise_storage_info()
        root_id = self.get_or_create_folder(folder_name)
        videos_id = self.get_or_create_folder(f"{folder_name}_Videos")
        uploaded: List[str] = []
        for folder_path, target_id in [
            (Path("anteprime"), root_id),
            (Path("anteprime/videos"), videos_id),
            (Path("neuro/volumes"), root_id),
        ]:
            if folder_path.exists():
                for p in sorted(folder_path.iterdir()):
                    if p.is_file():
                        fid = self.upload_file(p, folder_id=target_id)
                        if fid:
                            uploaded.append(f"{p.name} ({fid})")
        return {"account": info, "folder_id": root_id, "uploaded_count": len(uploaded), "uploaded_files": uploaded}


if __name__ == "__main__":
    report = MedicalDriveSync().sync_clinical_bundle()
    print("[OK] Connesso a Google Drive Enterprise:", report["account"])
    print(f"[OK] Sincronizzati {report['uploaded_count']} file nella cartella ID {report['folder_id']}:")
    for item in report["uploaded_files"]:
        print(" -", item)
