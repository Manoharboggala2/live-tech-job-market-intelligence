"""Private resume object storage abstraction (Phase 30.2.3)."""

from __future__ import annotations

import tempfile
import uuid
from pathlib import Path
from typing import Protocol


class ResumeStorageError(Exception):
    """Raised when storage key validation or file I/O fails."""


class ResumeStorage(Protocol):
    """Storage interface compatible with local disk and future private Cloudflare R2."""

    provider_name: str

    def generate_key(self, *, user_id: str, extension: str) -> str: ...

    def put_object(self, *, storage_key: str, data: bytes) -> None: ...

    def delete_object(self, *, storage_key: str) -> None: ...

    def exists(self, *, storage_key: str) -> bool: ...


class LocalResumeStorage:
    """Private local filesystem storage with strict path-traversal protection."""

    provider_name = "local"

    def __init__(self, base_dir: str | Path | None = None) -> None:
        raw_dir = str(base_dir or "").strip()
        root = Path(raw_dir) if raw_dir else Path(tempfile.gettempdir()) / "ltj_private_resumes"
        self._base_dir = root.resolve()
        self._base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_safe_path(self, storage_key: str) -> Path:
        if not storage_key or ".." in Path(storage_key).parts or storage_key.startswith(("/", "\\")):
            raise ResumeStorageError("Invalid storage key.")
        candidate = (self._base_dir / storage_key).resolve()
        try:
            candidate.relative_to(self._base_dir)
        except ValueError as exc:
            raise ResumeStorageError("Storage key escapes base directory.") from exc
        return candidate

    def generate_key(self, *, user_id: str, extension: str) -> str:
        safe_ext = extension.lower() if extension.startswith(".") else f".{extension.lower()}"
        return f"resumes/{user_id}/{uuid.uuid4().hex}{safe_ext}"

    def put_object(self, *, storage_key: str, data: bytes) -> None:
        target = self._resolve_safe_path(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def delete_object(self, *, storage_key: str) -> None:
        target = self._resolve_safe_path(storage_key)
        if target.exists() and target.is_file():
            target.unlink()

    def exists(self, *, storage_key: str) -> bool:
        target = self._resolve_safe_path(storage_key)
        return target.exists() and target.is_file()
