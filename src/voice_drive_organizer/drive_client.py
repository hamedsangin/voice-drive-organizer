"""Google Drive & Sheets API client supporting OAuth2 refresh tokens and Service Accounts."""

from __future__ import annotations

import io
import json
from pathlib import Path

from .audio_utils import is_supported_audio
from .models import DriveAudioItem

SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/spreadsheets",
]


def build_google_credentials(oauth_json: str = "", service_account_json: str = ""):
    """Create Google API credentials from OAuth2 JSON (personal Drive) or Service Account JSON."""
    if oauth_json:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        info = json.loads(oauth_json)
        creds = Credentials(
            token=info.get("token"),
            refresh_token=info["refresh_token"],
            token_uri=info.get("token_uri", "https://oauth2.googleapis.com/token"),
            client_id=info["client_id"],
            client_secret=info["client_secret"],
            scopes=SCOPES,
        )
        if not creds.valid:
            creds.refresh(Request())
        return creds

    if service_account_json:
        from google.oauth2 import service_account

        info = json.loads(service_account_json)
        return service_account.Credentials.from_service_account_info(info, scopes=SCOPES)

    raise ValueError("No Google credentials provided.")


class GoogleDriveClient:
    """Thin wrapper over Google Drive v3 and Google Sheets v4 APIs."""

    def __init__(self, oauth_json: str = "", service_account_json: str = "") -> None:
        from googleapiclient.discovery import build

        creds = build_google_credentials(
            oauth_json=oauth_json,
            service_account_json=service_account_json,
        )
        self._drive = build("drive", "v3", credentials=creds, cache_discovery=False)
        self._sheets = build("sheets", "v4", credentials=creds, cache_discovery=False)

    def list_inbox_audio(self, inbox_folder_id: str) -> list[DriveAudioItem]:
        """List all non-trashed audio files inside the Drive inbox folder."""
        items: list[DriveAudioItem] = []
        page_token: str | None = None
        query = f"'{inbox_folder_id}' in parents and trashed = false"

        while True:
            resp = (
                self._drive.files()
                .list(
                    q=query,
                    spaces="drive",
                    fields="nextPageToken, files(id, name, mimeType, size, createdTime, md5Checksum)",
                    pageToken=page_token,
                    supportsAllDrives=True,
                    includeItemsFromAllDrives=True,
                )
                .execute()
            )
            for f in resp.get("files", []):
                name = f.get("name", "")
                mime = f.get("mimeType", "")
                if mime.startswith("audio/") or is_supported_audio(name):
                    items.append(
                        DriveAudioItem(
                            file_id=f["id"],
                            name=name,
                            mime_type=mime,
                            size_bytes=int(f.get("size", 0) or 0),
                            created_time=f.get("createdTime", ""),
                            md5_checksum=f.get("md5Checksum", ""),
                        )
                    )
            page_token = resp.get("nextPageToken")
            if not page_token:
                break
        return items

    def list_existing_archive_md5s(self, root_folder_id: str, inbox_folder_id: str) -> set[str]:
        """Collect MD5 checksums of audio files already filed in archive subfolders."""
        md5s: set[str] = set()
        folder_resp = (
            self._drive.files()
            .list(
                q=(
                    f"'{root_folder_id}' in parents and "
                    "mimeType = 'application/vnd.google-apps.folder' and trashed = false"
                ),
                fields="files(id, name)",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            )
            .execute()
        )
        for folder in folder_resp.get("files", []):
            fid = folder["id"]
            if fid == inbox_folder_id:
                continue
            page_token: str | None = None
            while True:
                resp = (
                    self._drive.files()
                    .list(
                        q=f"'{fid}' in parents and trashed = false",
                        fields="nextPageToken, files(md5Checksum)",
                        pageToken=page_token,
                        supportsAllDrives=True,
                        includeItemsFromAllDrives=True,
                    )
                    .execute()
                )
                for f in resp.get("files", []):
                    if f.get("md5Checksum"):
                        md5s.add(f["md5Checksum"])
                page_token = resp.get("nextPageToken")
                if not page_token:
                    break
        return md5s

    def download_file(self, file_id: str, destination: Path) -> Path:
        from googleapiclient.http import MediaIoBaseDownload

        destination.parent.mkdir(parents=True, exist_ok=True)
        request = self._drive.files().get_media(fileId=file_id, supportsAllDrives=True)
        with destination.open("wb") as fh:
            downloader = MediaIoBaseDownload(fh, request, chunksize=8 * 1024 * 1024)
            done = False
            while not done:
                _, done = downloader.next_chunk()
        return destination

    def ensure_subfolder(self, parent_id: str, folder_name: str) -> str:
        safe_name = folder_name.replace("'", "\\'")
        resp = (
            self._drive.files()
            .list(
                q=(
                    f"'{parent_id}' in parents and name = '{safe_name}' and "
                    "mimeType = 'application/vnd.google-apps.folder' and trashed = false"
                ),
                fields="files(id)",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            )
            .execute()
        )
        files = resp.get("files", [])
        if files:
            return files[0]["id"]

        created = (
            self._drive.files()
            .create(
                body={
                    "name": folder_name,
                    "mimeType": "application/vnd.google-apps.folder",
                    "parents": [parent_id],
                },
                fields="id",
                supportsAllDrives=True,
            )
            .execute()
        )
        return created["id"]

    def move_and_rename(
        self,
        file_id: str,
        *,
        new_name: str,
        from_parent_id: str,
        to_parent_id: str,
        description: str = "",
    ) -> str:
        body: dict = {"name": new_name}
        if description:
            body["description"] = description
        self._drive.files().update(
            fileId=file_id,
            body=body,
            addParents=to_parent_id,
            removeParents=from_parent_id,
            fields="id, parents",
            supportsAllDrives=True,
        ).execute()
        return f"https://drive.google.com/file/d/{file_id}/view"

    def upload_html_as_gdoc(self, parent_id: str, doc_title: str, html_content: str) -> tuple[str, str]:
        from googleapiclient.http import MediaIoBaseUpload

        media = MediaIoBaseUpload(
            io.BytesIO(html_content.encode("utf-8")),
            mimetype="text/html",
            resumable=True,
        )
        created = (
            self._drive.files()
            .create(
                body={
                    "name": doc_title,
                    "mimeType": "application/vnd.google-apps.document",
                    "parents": [parent_id],
                },
                media_body=media,
                fields="id",
                supportsAllDrives=True,
            )
            .execute()
        )
        doc_id = created["id"]
        return doc_id, f"https://docs.google.com/document/d/{doc_id}/edit"

    def get_sheet_row_count(self, spreadsheet_id: str) -> int:
        resp = (
            self._sheets.spreadsheets()
            .values()
            .get(spreadsheetId=spreadsheet_id, range="A:A")
            .execute()
        )
        return len(resp.get("values", []))

    def append_sheet_row(self, spreadsheet_id: str, values: list[object]) -> None:
        self._sheets.spreadsheets().values().append(
            spreadsheetId=spreadsheet_id,
            range="A1",
            valueInputOption="USER_ENTERED",
            insertDataOption="INSERT_ROWS",
            body={"values": [values]},
        ).execute()

    def search_archive(self, root_folder_id: str, query_text: str, limit: int = 20) -> list[dict]:
        """Full-text search across Google Docs and audio filenames inside the archive."""
        safe_q = query_text.replace("'", "\\'")
        resp = (
            self._drive.files()
            .list(
                q=(
                    f"trashed = false and "
                    f"(fullText contains '{safe_q}' or name contains '{safe_q}')"
                ),
                pageSize=limit,
                fields="files(id, name, mimeType, webViewLink, modifiedTime, parents)",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            )
            .execute()
        )
        return resp.get("files", [])
