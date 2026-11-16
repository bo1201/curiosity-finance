"""
Upload the reconciliation workbook to Google Drive as a Google Sheet.

Folder layout (created on first run, reused afterwards):
    My Drive / Account Reconciliation / Prepaid / Prepaid Recon 2026-10

Auth: OAuth refresh token for your own Google account (works with a personal
Gmail; service accounts have no Drive storage of their own). Uses the
drive.file scope, so the app can only see files and folders it created.

Required environment variables (GitHub secrets):
    GDRIVE_CLIENT_ID, GDRIVE_CLIENT_SECRET, GDRIVE_REFRESH_TOKEN
"""

from __future__ import annotations

import os
from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/drive.file"]
FOLDER = "application/vnd.google-apps.folder"
SHEET = "application/vnd.google-apps.spreadsheet"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _service():
    creds = Credentials(
        token=None,
        refresh_token=os.environ["GDRIVE_REFRESH_TOKEN"],
        client_id=os.environ["GDRIVE_CLIENT_ID"],
        client_secret=os.environ["GDRIVE_CLIENT_SECRET"],
        token_uri="https://oauth2.googleapis.com/token",
        scopes=SCOPES,
    )
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _find(service, name: str, parent: str, mime: str | None = None) -> str | None:
    q = f"name = '{name}' and '{parent}' in parents and trashed = false"
    if mime:
        q += f" and mimeType = '{mime}'"
    files = service.files().list(q=q, fields="files(id)", spaces="drive").execute()["files"]
    return files[0]["id"] if files else None


def _folder(service, name: str, parent: str) -> str:
    return _find(service, name, parent, FOLDER) or service.files().create(
        body={"name": name, "mimeType": FOLDER, "parents": [parent]}, fields="id"
    ).execute()["id"]


def upload_to_drive(xlsx_path: str | Path, root_folder: str, account_folder: str, sheet_name: str) -> str:
    """Upload as a Google Sheet (so formulas calculate). Replaces an earlier run for the same period."""
    service = _service()
    root = _folder(service, root_folder, "root")
    folder = _folder(service, account_folder, root)

    existing = _find(service, sheet_name, folder)
    if existing:
        service.files().update(fileId=existing, body={"trashed": True}).execute()

    created = service.files().create(
        body={"name": sheet_name, "parents": [folder], "mimeType": SHEET},
        media_body=MediaFileUpload(str(xlsx_path), mimetype=XLSX),
        fields="id, webViewLink",
    ).execute()
    return created["webViewLink"]


def upload_doc(html_path: str | Path, root_folder: str, sub_folder: str, doc_name: str) -> str:
    """Upload an HTML file as a Google Doc into root_folder / sub_folder. Replaces an earlier copy."""
    service = _service()
    folder = _folder(service, sub_folder, _folder(service, root_folder, "root"))
    existing = _find(service, doc_name, folder)
    if existing:
        service.files().update(fileId=existing, body={"trashed": True}).execute()
    created = service.files().create(
        body={"name": doc_name, "parents": [folder], "mimeType": "application/vnd.google-apps.document"},
        media_body=MediaFileUpload(str(html_path), mimetype="text/html"),
        fields="id, webViewLink",
    ).execute()
    return created["webViewLink"]


def ensure_folders(root_folder: str, sub_folder: str) -> str:
    """Create root_folder / sub_folder once (before parallel uploads, so jobs don't race to create duplicates)."""
    service = _service()
    return _folder(service, sub_folder, _folder(service, root_folder, "root"))
