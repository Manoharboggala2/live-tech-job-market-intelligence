"""Secure resume validation and text extraction for PDF and DOCX (Phase 30.2.3)."""

from __future__ import annotations

import io
import zipfile
from pathlib import PurePosixPath

import docx
import pypdf

ALLOWED_MIME_BY_EXT: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class ResumeValidationError(Exception):
    """Raised when uploaded file fails extension, MIME, size, or signature checks."""


class ResumeExtractionError(Exception):
    """Raised when text cannot be safely extracted from a resume file."""


def validate_resume_file(
    *,
    filename: str | None,
    content_type: str | None,
    data: bytes,
    max_bytes: int = 5 * 1024 * 1024,
) -> tuple[str, str, str]:
    """Validate extension, MIME type, size, and file magic signature.

    Returns `(safe_display_filename, extension, normalized_content_type)`.
    """
    raw_name = (filename or "").replace("\\", "/").strip()
    base_name = PurePosixPath(raw_name).name
    if not base_name or base_name in {".", ".."}:
        raise ResumeValidationError("A valid filename is required.")

    ext = PurePosixPath(base_name).suffix.lower()
    if ext not in ALLOWED_MIME_BY_EXT:
        raise ResumeValidationError("Only PDF and DOCX resume files are supported.")

    expected_mime = ALLOWED_MIME_BY_EXT[ext]
    normalized_mime = (content_type or "").split(";", 1)[0].strip().lower()
    if normalized_mime != expected_mime:
        raise ResumeValidationError(
            "File MIME type does not match the uploaded file extension."
        )

    if not data:
        raise ResumeValidationError("Uploaded file is empty.")
    if len(data) > max_bytes:
        raise ResumeValidationError("Resume file exceeds the 5 MB maximum size limit.")

    if ext == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise ResumeValidationError("File signature does not match a valid PDF document.")
    elif ext == ".docx":
        if not data.startswith(b"PK\x03\x04"):
            raise ResumeValidationError("File signature does not match a valid DOCX document.")
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" not in zf.namelist():
                    raise ResumeValidationError(
                        "DOCX archive is missing required document content."
                    )
        except ResumeValidationError:
            raise
        except Exception as exc:
            raise ResumeValidationError("Invalid or corrupted DOCX archive.") from exc

    return base_name[:255], ext, expected_mime


def extract_resume_text(
    *,
    extension: str,
    data: bytes,
    max_pages: int = 25,
    max_chars: int = 200_000,
) -> str:
    """Safely extract plain text from validated PDF or DOCX bytes without logging content."""
    if extension == ".pdf":
        return _extract_pdf_text(data=data, max_pages=max_pages, max_chars=max_chars)
    if extension == ".docx":
        return _extract_docx_text(data=data, max_chars=max_chars)
    raise ResumeExtractionError("Unsupported resume file format.")


def _extract_pdf_text(*, data: bytes, max_pages: int, max_chars: int) -> str:
    try:
        reader = pypdf.PdfReader(io.BytesIO(data), strict=False)
    except Exception as exc:
        raise ResumeExtractionError("Unable to parse PDF file; it may be corrupted.") from exc

    if getattr(reader, "is_encrypted", False):
        raise ResumeExtractionError(
            "Encrypted or password-protected PDF files cannot be processed."
        )

    chunks: list[str] = []
    total_chars = 0
    try:
        for page in reader.pages[:max_pages]:
            text = (page.extract_text() or "").strip()
            if text:
                chunks.append(text)
                total_chars += len(text)
                if total_chars >= max_chars:
                    break
    except Exception as exc:
        raise ResumeExtractionError("Unable to extract text from PDF file.") from exc

    combined = "\n".join(chunks)[:max_chars].strip()
    if not combined:
        raise ResumeExtractionError("No readable text was found in the PDF file.")
    return combined


def _extract_docx_text(*, data: bytes, max_chars: int) -> str:
    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise ResumeExtractionError("Unable to parse DOCX file; it may be corrupted.") from exc

    chunks: list[str] = []
    total_chars = 0

    for para in document.paragraphs:
        text = para.text.strip()
        if text:
            chunks.append(text)
            total_chars += len(text)
            if total_chars >= max_chars:
                break

    if total_chars < max_chars:
        for table in document.tables:
            for row in table.rows:
                for cell in row.cells:
                    text = cell.text.strip()
                    if text:
                        chunks.append(text)
                        total_chars += len(text)
                        if total_chars >= max_chars:
                            break
                if total_chars >= max_chars:
                    break
            if total_chars >= max_chars:
                break

    combined = "\n".join(chunks)[:max_chars].strip()
    if not combined:
        raise ResumeExtractionError("No readable text was found in the DOCX file.")
    return combined
