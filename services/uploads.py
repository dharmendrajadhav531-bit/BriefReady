"""Safe local image upload validation and storage for design listings."""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Any

from flask import current_app
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

DEFAULT_ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
DEFAULT_ATTACHMENT_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".txt"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024  # 5 MB

ALLOWED_MIME_PREFIX = "image/"
MIME_BY_EXT = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".pdf": "application/pdf",
    ".txt": "text/plain",
}


def _matches_image_signature(header: bytes, ext: str) -> bool:
    """Validate real image file magic bytes to reject spoofed non-image uploads."""
    if ext == ".png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in {".jpg", ".jpeg"}:
        return header.startswith(b"\xff\xd8\xff")
    if ext == ".gif":
        return header.startswith(b"GIF87a") or header.startswith(b"GIF89a")
    if ext == ".webp":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    return False


def save_design_image(file_storage: FileStorage | None) -> tuple[str | None, str | None]:
    """Validate and securely save an uploaded website preview image.

    Returns (relative_static_path, error_message).
    When no file is provided, returns (None, None).
    """
    if file_storage is None or not (file_storage.filename or "").strip():
        return None, None

    original_name = secure_filename(file_storage.filename or "")
    if not original_name:
        return None, "Invalid image filename."

    ext = Path(original_name).suffix.lower()
    allowed_exts = set(
        current_app.config.get("ALLOWED_IMAGE_EXTENSIONS", DEFAULT_ALLOWED_EXTENSIONS)
    )
    if ext not in allowed_exts:
        allowed_list = ", ".join(sorted(e.lstrip(".").upper() for e in allowed_exts))
        return None, f"Unsupported image type. Allowed formats: {allowed_list}."

    mimetype = (file_storage.mimetype or "").strip().lower()
    if mimetype and not mimetype.startswith(ALLOWED_MIME_PREFIX):
        return None, "Uploaded file must be a valid image."

    stream = file_storage.stream
    stream.seek(0, os.SEEK_END)
    size_bytes = stream.tell()
    stream.seek(0)

    if size_bytes <= 0:
        return None, "Uploaded image file is empty."
    if size_bytes > MAX_IMAGE_BYTES:
        return None, "Preview image must be 5 MB or smaller."

    header = stream.read(16)
    stream.seek(0)
    if not _matches_image_signature(header, ext):
        return None, "File contents do not match a valid PNG, JPEG, GIF, or WebP image."

    upload_dir = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)

    unique_name = f"{uuid.uuid4().hex}{ext}"
    destination = (upload_dir / unique_name).resolve()

    # Defense-in-depth path traversal check
    if destination.parent != upload_dir:
        return None, "Unsafe upload destination rejected."

    file_storage.save(str(destination))

    static_root = Path(current_app.static_folder or "").resolve()
    try:
        rel_path = destination.relative_to(static_root).as_posix()
    except ValueError:
        # Custom UPLOAD_FOLDER outside static/ during tests or deployment
        rel_path = f"uploads/designs/{unique_name}"

    return rel_path, None


def delete_design_image_file(relative_static_path: str | None) -> None:
    """Safely delete an uploaded image strictly inside UPLOAD_FOLDER (ignores demo SVGs)."""
    if not relative_static_path or not relative_static_path.startswith("uploads/designs/"):
        return
    try:
        upload_dir = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
        filename = Path(relative_static_path).name
        target = (upload_dir / filename).resolve()
        if target.parent == upload_dir and target.is_file():
            target.unlink()
    except OSError:
        pass


def _matches_attachment_content(stream: Any, ext: str) -> bool:
    """Verify file magic bytes or safe UTF-8 text content for attachments."""
    header = stream.read(16)
    stream.seek(0)
    if ext in DEFAULT_ALLOWED_EXTENSIONS:
        return _matches_image_signature(header, ext)
    if ext == ".pdf":
        return header.startswith(b"%PDF-")
    if ext == ".txt":
        sample = stream.read(4096)
        stream.seek(0)
        if b"\x00" in sample:
            return False
        try:
            sample.decode("utf-8")
            return True
        except UnicodeDecodeError:
            return False
    return False


def save_private_attachment(
    file_storage: FileStorage | None,
    subdir: str = "messages",
) -> tuple[dict[str, Any] | None, str | None]:
    """Validate and save a private message/project attachment outside static/.

    Returns (metadata_dict, error_message).
    """
    if file_storage is None or not (file_storage.filename or "").strip():
        return None, None

    if subdir not in {"messages", "projects"}:
        return None, "Invalid attachment bucket."

    original_name = secure_filename(file_storage.filename or "")
    if not original_name:
        return None, "Invalid attachment filename."

    ext = Path(original_name).suffix.lower()
    allowed_exts = set(
        current_app.config.get("ALLOWED_ATTACHMENT_EXTENSIONS", DEFAULT_ATTACHMENT_EXTENSIONS)
    )
    if ext not in allowed_exts:
        allowed_list = ", ".join(sorted(e.lstrip(".").upper() for e in allowed_exts))
        return None, f"Unsupported attachment type. Allowed formats: {allowed_list}."

    stream = file_storage.stream
    stream.seek(0, os.SEEK_END)
    size_bytes = stream.tell()
    stream.seek(0)

    if size_bytes <= 0:
        return None, "Uploaded attachment is empty."
    if size_bytes > MAX_ATTACHMENT_BYTES:
        return None, "Attachments must be 5 MB or smaller."

    if not _matches_attachment_content(stream, ext):
        return None, "File content does not match its declared type."

    base_dir = Path(current_app.config["ATTACHMENT_FOLDER"]).resolve()
    target_dir = (base_dir / subdir).resolve()
    if target_dir.parent != base_dir:
        return None, "Unsafe attachment directory rejected."
    target_dir.mkdir(parents=True, exist_ok=True)

    stored_name = f"{uuid.uuid4().hex}{ext}"
    destination = (target_dir / stored_name).resolve()
    if destination.parent != target_dir:
        return None, "Unsafe attachment path rejected."

    file_storage.save(str(destination))
    return (
        {
            "original_filename": original_name[:200],
            "stored_filename": stored_name,
            "mime_type": MIME_BY_EXT.get(ext, "application/octet-stream"),
            "size_bytes": int(size_bytes),
            "is_image": ext in DEFAULT_ALLOWED_EXTENSIONS,
        },
        None,
    )


def resolve_private_attachment_path(stored_filename: str, subdir: str = "messages") -> Path | None:
    """Safely resolve a private attachment path, preventing traversal."""
    if subdir not in {"messages", "projects"}:
        return None
    if not stored_filename or "/" in stored_filename or "\\" in stored_filename or ".." in stored_filename:
        return None
    base_dir = Path(current_app.config["ATTACHMENT_FOLDER"]).resolve()
    target_dir = (base_dir / subdir).resolve()
    candidate = (target_dir / stored_filename).resolve()
    if candidate.parent != target_dir or not candidate.is_file():
        return None
    return candidate
