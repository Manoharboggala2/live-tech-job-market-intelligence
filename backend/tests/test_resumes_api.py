"""Offline unit & API tests for Phase 30.2.3 resume upload, extraction, and skill review."""

from __future__ import annotations

import io
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock

import docx
import pypdf
import pytest
from fastapi.testclient import TestClient

from app.api.auth import get_auth_service
from app.api.resumes import get_resumes_service
from app.core import database as db_module
from app.core.config import Settings
from app.core.security import auth_rate_limiter
from app.main import create_app
from app.services.auth import AuthService
from app.services.resume_storage import LocalResumeStorage, ResumeStorageError
from app.services.resumes import ResumesService
from tests.test_auth_api import _InMemoryAuthRepo


def _make_pdf_with_text(text: str) -> bytes:
    """Create a minimal valid single-page PDF containing readable ASCII text."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )
    return bytes(out)


def _make_encrypted_pdf() -> bytes:
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt("secret123")
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _make_docx_with_text(text: str) -> bytes:
    document = docx.Document()
    document.add_paragraph(text)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


class _InMemoryResumesRepo:
    def __init__(self, auth_repo: _InMemoryAuthRepo) -> None:
        self._auth = auth_repo
        self.resumes: dict[str, dict] = {}
        self.canonical_skills: list[dict] = [
            {"skill_id": 1, "name": "Python", "category": "Language", "aliases": ["Py"]},
            {"skill_id": 2, "name": "FastAPI", "category": "Backend", "aliases": []},
            {"skill_id": 3, "name": "PostgreSQL", "category": "Database", "aliases": ["Postgres"]},
            {"skill_id": 4, "name": "React", "category": "Frontend", "aliases": ["ReactJS", "React.js"]},
            {"skill_id": 5, "name": "Go", "category": "Language", "aliases": ["Golang"]},
        ]
        self.user_skills: dict[str, dict[int, dict]] = {}

    async def record_resume_consent(self, user_id: str) -> None:
        prof = self._auth.profiles_by_user.setdefault(user_id, {"user_id": user_id})
        prof["resume_consent_given"] = True
        prof.setdefault("resume_consent_at", datetime.now(timezone.utc))

    async def create_resume(self, **kwargs) -> dict:
        for r in self.resumes.values():
            if r["user_id"] == kwargs["user_id"] and r["deleted_at"] is None:
                r["is_current"] = False
        rid = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        row = {
            "resume_id": rid,
            "user_id": kwargs["user_id"],
            "original_filename": kwargs["original_filename"],
            "content_type": kwargs["content_type"],
            "file_size_bytes": kwargs["file_size_bytes"],
            "sha256_hash": kwargs["sha256_hash"],
            "storage_provider": kwargs["storage_provider"],
            "storage_key": kwargs["storage_key"],
            "processing_status": kwargs["processing_status"],
            "processing_error": None,
            "is_current": True,
            "created_at": now,
            "updated_at": now,
            "deleted_at": None,
        }
        self.resumes[rid] = row
        return dict(row)

    async def update_resume_status(
        self, *, resume_id: str, user_id: str, processing_status: str, processing_error: str | None = None
    ):
        r = self.resumes.get(resume_id)
        if not r or r["user_id"] != user_id or r["deleted_at"] is not None:
            return None
        r["processing_status"] = processing_status
        r["processing_error"] = processing_error
        r["updated_at"] = datetime.now(timezone.utc)
        return dict(r)

    async def list_resumes(self, user_id: str):
        rows = [
            dict(r)
            for r in self.resumes.values()
            if r["user_id"] == user_id and r["deleted_at"] is None
        ]
        return sorted(rows, key=lambda x: x["created_at"], reverse=True)

    async def get_resume(self, *, resume_id: str, user_id: str):
        r = self.resumes.get(resume_id)
        if not r or r["user_id"] != user_id or r["deleted_at"] is not None:
            return None
        return dict(r)

    async def soft_delete_resume(self, *, resume_id: str, user_id: str):
        r = self.resumes.get(resume_id)
        if not r or r["user_id"] != user_id or r["deleted_at"] is not None:
            return None
        r["deleted_at"] = datetime.now(timezone.utc)
        r["is_current"] = False
        return r["storage_key"]

    async def list_canonical_skills_with_aliases(self):
        return list(self.canonical_skills)

    async def insert_extracted_skills(self, *, user_id: str, detected: list[tuple[int, float]]) -> None:
        user_map = self.user_skills.setdefault(user_id, {})
        canon_by_id = {c["skill_id"]: c for c in self.canonical_skills}
        now = datetime.now(timezone.utc)
        for sid, conf in detected:
            # ON CONFLICT DO NOTHING: preserve existing/confirmed/manual skills
            if sid in user_map:
                continue
            canon = canon_by_id[sid]
            user_map[sid] = {
                "user_skill_id": str(uuid.uuid4()),
                "skill_id": sid,
                "name": canon["name"],
                "category": canon["category"],
                "source": "resume_extracted",
                "status": "pending_review",
                "confidence": conf,
                "updated_at": now,
            }

    async def list_resume_extracted_skills(self, user_id: str):
        rows = [
            dict(s)
            for s in self.user_skills.get(user_id, {}).values()
            if s["source"] == "resume_extracted"
        ]
        return sorted(rows, key=lambda x: x["name"].lower())

    async def review_user_skill(self, *, user_id: str, skill_id: int, status: str):
        row = self.user_skills.get(user_id, {}).get(skill_id)
        if not row:
            return None
        row["status"] = status
        row["updated_at"] = datetime.now(timezone.utc)
        return dict(row)


def _build_client(monkeypatch, tmp_path: Path):
    auth_rate_limiter.clear()
    monkeypatch.setattr(db_module.db_manager, "open", AsyncMock())
    monkeypatch.setattr(db_module.db_manager, "close", AsyncMock())
    auth_repo = _InMemoryAuthRepo()
    resumes_repo = _InMemoryResumesRepo(auth_repo)
    storage = LocalResumeStorage(tmp_path)
    settings = Settings(
        app_env="test",
        jwt_secret_key="test-secret-key-32-bytes-minimum!!",
        resume_storage_dir=str(tmp_path),
    )
    app = create_app()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(auth_repo, settings)
    app.dependency_overrides[get_resumes_service] = lambda: ResumesService(
        resumes_repo, storage, settings
    )
    return TestClient(app), resumes_repo, storage


def _register_token(client: TestClient, email: str) -> tuple[str, str]:
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": "StrongPassword9!", "full_name": "Resume Tester"},
    )
    assert resp.status_code == 201
    data = resp.json()
    return data["access_token"], data["user"]["user_id"]


def test_local_storage_blocks_path_traversal(tmp_path: Path) -> None:
    storage = LocalResumeStorage(tmp_path)
    with pytest.raises(ResumeStorageError):
        storage.put_object(storage_key="../escape.pdf", data=b"bad")
    with pytest.raises(ResumeStorageError):
        storage.delete_object(storage_key="/abs/path.pdf")


def test_pdf_upload_extraction_aliases_preserve_confirmed_and_review(monkeypatch, tmp_path: Path) -> None:
    client, repo, storage = _build_client(monkeypatch, tmp_path)
    with client:
        tok, uid = _register_token(client, "pdf@example.com")

        # Pre-seed Python as user_added + confirmed so resume extraction MUST preserve it
        repo.user_skills[uid] = {
            1: {
                "user_skill_id": str(uuid.uuid4()),
                "skill_id": 1,
                "name": "Python",
                "category": "Language",
                "source": "user_added",
                "status": "confirmed",
                "confidence": None,
                "updated_at": datetime.now(timezone.utc),
            }
        }

        pdf_bytes = _make_pdf_with_text("Senior Engineer skilled in Python, ReactJS and Postgres")

        # Consent required
        no_consent = client.post(
            "/api/users/me/resumes",
            headers={"Authorization": f"Bearer {tok}"},
            files={"file": ("resume.pdf", pdf_bytes, "application/pdf")},
            data={"consent": "false"},
        )
        assert no_consent.status_code == 400

        # Valid PDF upload
        up = client.post(
            "/api/users/me/resumes",
            headers={"Authorization": f"Bearer {tok}"},
            files={"file": ("../../evil/resume.pdf", pdf_bytes, "application/pdf")},
            data={"consent": "true"},
        )
        assert up.status_code == 201
        body = up.json()
        assert body["resume"]["original_filename"] == "resume.pdf"
        assert body["resume"]["processing_status"] == "completed"
        assert "storage_key" not in body["resume"]

        # Python was preserved as user_added + confirmed; React (ReactJS alias) & PostgreSQL (Postgres alias) are pending_review
        assert repo.user_skills[uid][1]["source"] == "user_added"
        assert repo.user_skills[uid][1]["status"] == "confirmed"

        extracted = {s["name"]: s for s in body["extracted_skills"]}
        assert "Python" not in extracted
        assert extracted["React"]["status"] == "pending_review"
        assert extracted["PostgreSQL"]["status"] == "pending_review"
        assert "Go" not in extracted  # "Postgres" must NOT false-match "Go"

        # Review skills: confirm React, reject PostgreSQL
        r_conf = client.put(
            f"/api/users/me/skills/{extracted['React']['skill_id']}/review",
            headers={"Authorization": f"Bearer {tok}"},
            json={"status": "confirmed"},
        )
        assert r_conf.status_code == 200
        assert r_conf.json()["status"] == "confirmed"

        r_rej = client.put(
            f"/api/users/me/skills/{extracted['PostgreSQL']['skill_id']}/review",
            headers={"Authorization": f"Bearer {tok}"},
            json={"status": "rejected"},
        )
        assert r_rej.status_code == 200
        assert r_rej.json()["status"] == "rejected"

        # Isolation check: User B cannot access User A's resume
        tok_b, _ = _register_token(client, "other@example.com")
        rid = body["resume"]["resume_id"]
        assert (
            client.get(
                f"/api/users/me/resumes/{rid}",
                headers={"Authorization": f"Bearer {tok_b}"},
            ).status_code
            == 404
        )
        assert (
            client.delete(
                f"/api/users/me/resumes/{rid}",
                headers={"Authorization": f"Bearer {tok_b}"},
            ).status_code
            == 404
        )

        # Delete resume and verify storage file cleanup
        stored_key = repo.resumes[rid]["storage_key"]
        assert storage.exists(storage_key=stored_key) is True
        del_resp = client.delete(
            f"/api/users/me/resumes/{rid}",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert del_resp.status_code == 200
        assert storage.exists(storage_key=stored_key) is False


def test_docx_upload_validation_and_corrupted_encrypted_handling(monkeypatch, tmp_path: Path) -> None:
    client, _, _ = _build_client(monkeypatch, tmp_path)
    with client:
        tok, _ = _register_token(client, "docx@example.com")

        # Valid DOCX
        docx_bytes = _make_docx_with_text("Built microservices with FastAPI and Python.")
        ok = client.post(
            "/api/users/me/resumes",
            headers={"Authorization": f"Bearer {tok}"},
            files={
                "file": (
                    "cv.docx",
                    docx_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
            data={"consent": "true"},
        )
        assert ok.status_code == 201
        assert ok.json()["resume"]["processing_status"] == "completed"
        names = {s["name"] for s in ok.json()["extracted_skills"]}
        assert {"FastAPI", "Python"}.issubset(names)

        # Oversized (> 5 MB)
        big = client.post(
            "/api/users/me/resumes",
            headers={"Authorization": f"Bearer {tok}"},
            files={"file": ("big.pdf", b"%PDF-" + b"0" * (5 * 1024 * 1024 + 10), "application/pdf")},
            data={"consent": "true"},
        )
        assert big.status_code == 413

        # Unsupported extension
        bad_ext = client.post(
            "/api/users/me/resumes",
            headers={"Authorization": f"Bearer {tok}"},
            files={"file": ("notes.txt", b"Python", "text/plain")},
            data={"consent": "true"},
        )
        assert bad_ext.status_code == 400

        # MIME / signature mismatch
        mismatch = client.post(
            "/api/users/me/resumes",
            headers={"Authorization": f"Bearer {tok}"},
            files={"file": ("fake.pdf", b"NOT_A_PDF", "application/pdf")},
            data={"consent": "true"},
        )
        assert mismatch.status_code == 400

        # Corrupted PDF -> safely records failed status
        corrupt = client.post(
            "/api/users/me/resumes",
            headers={"Authorization": f"Bearer {tok}"},
            files={"file": ("corrupt.pdf", b"%PDF-1.4\ngarbage_bytes", "application/pdf")},
            data={"consent": "true"},
        )
        assert corrupt.status_code == 201
        assert corrupt.json()["resume"]["processing_status"] == "failed"

        # Encrypted PDF -> safely records failed status
        enc = client.post(
            "/api/users/me/resumes",
            headers={"Authorization": f"Bearer {tok}"},
            files={"file": ("locked.pdf", _make_encrypted_pdf(), "application/pdf")},
            data={"consent": "true"},
        )
        assert enc.status_code == 201
        assert enc.json()["resume"]["processing_status"] == "failed"
        assert "Encrypted" in (enc.json()["resume"]["processing_error"] or "")
