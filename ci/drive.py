"""
Google Drive uploads for the close: everything goes under one project folder.

    Curiosity AI / Account Recon / <YYYY-MM> /   reconciliation workbooks (per account, B/S and P&L consolidated)
    Curiosity AI / Curiosity AI /                 company data room (generate/build_drive_package.py)
    Curiosity AI / Recon Template / <YYYY-MM> /   blank reconciliation templates + close checklist

.xlsx files become Google Sheets (so formulas calculate) and .html files become Google Docs. Uploading a file with
the same name into the same folder replaces the earlier copy (the old one goes to Drive's trash).

Auth: OAuth refresh token for the Drive owner (works with a personal Gmail). drive.file scope: the app only sees
files and folders it created. Environment variables / GitHub secrets: GDRIVE_CLIENT_ID, GDRIVE_CLIENT_SECRET,
GDRIVE_REFRESH_TOKEN.
"""
from __future__ import annotations

import os
from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/drive.file"]
FOLDER = "application/vnd.google-apps.folder"
CONVERT = {
    ".xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/vnd.google-apps.spreadsheet"),
    ".html": ("text/html", "application/vnd.google-apps.document"),
}
PROJECT = "Curiosity AI"
RECON = [PROJECT, "Account Recon"]
DATA_ROOM = [PROJECT, "Curiosity AI"]
TEMPLATES = [PROJECT, "Recon Template"]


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
    q = f"name = '{name.replace(chr(39), chr(92) + chr(39))}' and '{parent}' in parents and trashed = false"
    if mime:
        q += f" and mimeType = '{mime}'"
    files = service.files().list(q=q, fields="files(id)", spaces="drive").execute()["files"]
    return files[0]["id"] if files else None


def _folder(service, name: str, parent: str) -> str:
    return _find(service, name, parent, FOLDER) or service.files().create(
        body={"name": name, "mimeType": FOLDER, "parents": [parent]}, fields="id"
    ).execute()["id"]


def ensure_path(parts: list[str], service=None) -> str:
    """Create (or find) My Drive / parts[0] / parts[1] / ... and return the last folder's id."""
    service = service or _service()
    parent = "root"
    for name in parts:
        parent = _folder(service, name, parent)
    return parent


def upload(path: str | Path, folder: list[str], name: str | None = None, service=None) -> str:
    """Upload one file into the folder path (converted to a Google Sheet / Doc); returns its link."""
    service = service or _service()
    path = Path(path)
    name = name or path.stem
    src_mime, google_mime = CONVERT[path.suffix.lower()]
    parent = ensure_path(folder, service)
    existing = _find(service, name, parent)
    if existing:
        service.files().update(fileId=existing, body={"trashed": True}).execute()
    return service.files().create(
        body={"name": name, "parents": [parent], "mimeType": google_mime},
        media_body=MediaFileUpload(str(path), mimetype=src_mime),
        fields="id, webViewLink",
    ).execute()["webViewLink"]


def folder_link(parts: list[str]) -> str:
    return f"https://drive.google.com/drive/folders/{ensure_path(parts)}"


def arrange(parts: list[str], service=None) -> None:
    """Keep a close folder in the order reviewers read it: account sheets by account number (1000 ... 3100), then the
    Balance Sheet consolidation, then the P&L, then the entity consolidation, then anything else. Names already sort that way; modified times are
    re-stamped (first = newest) so Drive's default 'Last modified' view shows the same order."""
    import re
    from datetime import datetime, timedelta, timezone
    service = service or _service()
    fid = ensure_path(parts, service)
    files = service.files().list(q=f"'{fid}' in parents and trashed = false", fields="files(id, name)", pageSize=1000).execute()["files"]

    def key(f):
        m = re.match(r"(\d{4})", f["name"])
        if m:
            return (0, int(m.group(1)), f["name"])
        if f["name"].startswith("Balance Sheet"):
            return (1, 0, f["name"])
        if f["name"].startswith("P&L"):
            return (2, 0, f["name"])
        if f["name"].startswith("Consolidation"):
            return (3, 0, f["name"])
        return (4, 0, f["name"])

    now = datetime.now(timezone.utc)
    for i, f in enumerate(sorted(files, key=key)):
        stamp = (now - timedelta(seconds=i)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        service.files().update(fileId=f["id"], body={"modifiedTime": stamp}).execute()
