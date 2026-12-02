"""Where ``hs.file_upload`` files go: ``./tmp/<per-session id>/<filename>``.

Each session gets its own folder, so two users uploading ``data.csv`` don't
overwrite each other, and ``file_upload`` only returns paths inside the current
session's folder: a hand-made POST can't point the script at another file.
"""

import uuid
from pathlib import Path
from typing import MutableMapping, Optional

UPLOAD_ROOT = Path("tmp")
SESSION_KEY = "_hs_upload_dir"


def save_upload(uploaded_file, session: MutableMapping) -> Optional[str]:
    """Save an uploaded file; return its path (relative to the working dir)."""
    # Keep only the final path component so "../../x" can't escape the folder.
    filename = Path(uploaded_file.name.replace("\\", "/")).name
    if filename in {"", ".", ".."}:
        return None
    if not session.get(SESSION_KEY):
        session[SESSION_KEY] = uuid.uuid4().hex
    folder = UPLOAD_ROOT / session[SESSION_KEY]
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / filename, "wb") as f:
        for chunk in uploaded_file.chunks():
            f.write(chunk)
    return (folder / filename).as_posix()


def is_own_upload(value, session: MutableMapping) -> bool:
    """True if ``value`` is a file this session uploaded."""
    folder_name = session.get(SESSION_KEY)
    if not value or not isinstance(value, str) or not folder_name:
        return False
    folder = (UPLOAD_ROOT / folder_name).resolve()
    path = Path(value).resolve()
    return path.parent == folder and path.is_file()
