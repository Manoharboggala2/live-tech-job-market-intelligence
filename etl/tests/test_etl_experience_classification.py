"""Offline unit and integration tests for Phase 30.1.8 ETL experience classification."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.connectors.base import SourceConnector
from app.core_loader.loader import CoreLoader
from app.core_loader.models import StagingRowInput
from app.core_loader.repository import (
    EXPECTED_EXPERIENCE_COLUMNS,
    InMemoryCoreRepository,
    PsycopgCoreRepository,
)
from app.models.raw import RawJobRecord
from app.pipeline.orchestrator import ETLOrchestrator
from app.pipeline.runner import IntegratedPipelineRunner
from app.staging.writer import InMemoryStagingWriter
from app.transformers.experience import (
    CLASSIFIER_VERSION,
    classify_experience,
    validate_experience_classification,
)


class _StubConnector(SourceConnector):
    def __init__(self, source_name: str, items: list[RawJobRecord]) -> None:
        self._source_name = source_name
        self._items = items

    @property
    def source_name(self) -> str:
        return self._source_name

    def fetch_raw_jobs(self):
        return iter(self._items)


def _make_raw(
    source_job_id: str,
    title: str,
    description: str | None,
    *,
    fetched_at: datetime | None = None,
) -> RawJobRecord:
    return RawJobRecord(
        source_name="greenhouse",
        source_job_id=source_job_id,
        fetched_at=fetched_at or datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc),
        raw_payload={
            "title": title,
            "company": "AcmeTech",
            "location": "Remote",
            "is_remote": True,
            "description": description,
            "skills": ["Python"],
            "absolute_url": f"https://boards.greenhouse.io/acme/jobs/{source_job_id}",
        },
    )


def test_experience_bridge_and_validation_constraints() -> None:
    assert CLASSIFIER_VERSION == "v1.0.0"
    res = classify_experience("Backend Engineer", "Requires 0-1 years of experience.")
    assert res.experience_level == "fresher"
    assert res.classification_status == "confirmed"

    with pytest.raises(ValueError, match="Invalid experience_level"):
        validate_experience_classification(
            SimpleNamespace(
                experience_level="executive",
                classification_status="confirmed",
                required_years_min=None,
                required_years_max=None,
                classifier_version="v1.0.0",
            )
        )
    with pytest.raises(ValueError, match="Invalid classification_status"):
        validate_experience_classification(
            SimpleNamespace(
                experience_level="fresher",
                classification_status="guessed",
                required_years_min=0,
                required_years_max=1,
                classifier_version="v1.0.0",
            )
        )
    with pytest.raises(ValueError, match="required_years_min"):
        validate_experience_classification(
            SimpleNamespace(
                experience_level="junior",
                classification_status="confirmed",
                required_years_min=-1,
                required_years_max=2,
                classifier_version="v1.0.0",
            )
        )


def test_end_to_end_staging_to_core_classifies_all_categories_and_handles_duplicates() -> None:
    t0 = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    raw_items = [
        _make_raw("j1", "Associate Engineer", "Requires 0-1 years of experience.", fetched_at=t0),
        _make_raw("j2", "Software Engineer Intern", "Summer internship in Berlin.", fetched_at=t0),
        _make_raw("j3", "Junior Backend Dev", "Requires 1-2 years of Python experience.", fetched_at=t0),
        _make_raw("j4", "Platform Engineer", "Must have 3-5 years of experience in AWS.", fetched_at=t0),
        _make_raw("j5", "Staff Engineer", "5+ years of experience building distributed systems.", fetched_at=t0),
        _make_raw("j6", "Full Stack Engineer", "Requires 3+ years of React experience.", fetched_at=t0),
        _make_raw("j7", "Graduate Software Engineer", "Join our engineering team.", fetched_at=t0),
        _make_raw("j8", "Data Engineer", None, fetched_at=t0),
        # Duplicate within run -> rejected by orchestrator dedup
        _make_raw("j1", "Associate Engineer", "Duplicate row", fetched_at=t0),
    ]

    staging_writer = InMemoryStagingWriter()
    core_repo = InMemoryCoreRepository(supports_job_url=True)
    runner = IntegratedPipelineRunner(
        orchestrator=ETLOrchestrator(staging_writer=staging_writer),
        staging_writer=staging_writer,
        core_repo=core_repo,
    )
    result = runner.run(
        [_StubConnector("greenhouse", raw_items)],
        dry_run=False,
        include_unknown_roles=True,
    )

    assert len(result.core.job_postings_inserted) == 8
    assert result.ingestion.run.records_rejected == 1

    by_id = {k[1]: v for k, v in core_repo.job_postings.items()}
    assert by_id["j1"]["experience_level"] == "fresher"
    assert by_id["j1"]["experience_classification_status"] == "confirmed"
    assert by_id["j1"]["experience_required_years_min"] == 0
    assert by_id["j1"]["experience_required_years_max"] == 1
    assert by_id["j1"]["experience_classifier_version"] == CLASSIFIER_VERSION

    assert by_id["j2"]["experience_level"] == "internship"
    assert by_id["j3"]["experience_level"] == "junior"
    assert by_id["j4"]["experience_level"] == "mid"
    assert by_id["j5"]["experience_level"] == "senior"
    assert by_id["j6"]["experience_level"] == "not_specified"
    assert by_id["j6"]["experience_classification_status"] == "ambiguous"
    assert by_id["j7"]["experience_level"] == "not_specified"
    assert by_id["j7"]["experience_classification_status"] == "not_specified"
    assert by_id["j8"]["experience_level"] == "not_specified"
    assert by_id["j8"]["experience_classification_status"] == "not_specified"

    # Reprocessing identical staging rows with update_existing_changed_fields=True produces 0 updates
    loader = CoreLoader(core_repo)
    reprocess = loader.run(
        dry_run=False,
        update_existing_changed_fields=True,
        include_unknown_roles=True,
    )
    assert len(reprocess.job_postings_updated) == 0
    assert len(reprocess.job_postings_inserted) == 0


def test_update_paths_recalculate_on_title_desc_or_version_change_and_protect_unchanged() -> None:
    t0 = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)

    core_repo = InMemoryCoreRepository(supports_job_url=True)
    core_repo.staging_rows = [
        StagingRowInput(
            1, "greenhouse", "u1",
            {"title": "Backend Engineer", "company": "AcmeTech", "description": "Build APIs.", "skills": ["Python"]},
            t0, "validated",
        ),
        StagingRowInput(
            2, "greenhouse", "u2",
            {"title": "Platform Engineer", "company": "AcmeTech", "description": "Join our team.", "skills": ["Python"]},
            t0, "validated",
        ),
        StagingRowInput(
            3, "greenhouse", "u3",
            {"title": "Software Engineer", "company": "AcmeTech", "description": "Learn and build.", "skills": ["Python"]},
            t0, "validated",
        ),
        StagingRowInput(
            4, "greenhouse", "u4",
            {"title": "Staff Engineer", "company": "AcmeTech", "description": "6+ years of experience in Go.", "skills": ["Python"]},
            t0, "validated",
        ),
    ]
    loader = CoreLoader(core_repo)
    init_report = loader.run(dry_run=False, include_unknown_roles=True)
    assert len(init_report.job_postings_inserted) == 4

    # Simulate u4 having an older classifier version in DB
    core_repo.job_postings[("greenhouse", "u4")]["experience_classifier_version"] = "v0.9.0"
    core_repo.job_postings[("greenhouse", "u4")]["experience_level"] = "mid"

    # At t1:
    # u1: unchanged title/desc + current version -> protected (no update)
    # u2: description changes from unspecified to 3-5 years -> recalculated to mid
    # u3: title changes to Intern -> recalculated to internship
    # u4: unchanged title/desc, but older classifier version 'v0.9.0' -> recalculated to senior
    core_repo.staging_rows = [
        StagingRowInput(
            1, "greenhouse", "u1",
            {"title": "Backend Engineer", "company": "AcmeTech", "description": "Build APIs.", "skills": ["Python"]},
            t1, "validated",
        ),
        StagingRowInput(
            2, "greenhouse", "u2",
            {"title": "Platform Engineer", "company": "AcmeTech", "description": "3-5 years of experience in AWS.", "skills": ["Python"]},
            t1, "validated",
        ),
        StagingRowInput(
            3, "greenhouse", "u3",
            {"title": "Software Engineer Intern", "company": "AcmeTech", "description": "Learn and build.", "skills": ["Python"]},
            t1, "validated",
        ),
        StagingRowInput(
            4, "greenhouse", "u4",
            {"title": "Staff Engineer", "company": "AcmeTech", "description": "6+ years of experience in Go.", "skills": ["Python"]},
            t1, "validated",
        ),
    ]

    report = loader.run(
        dry_run=False,
        update_existing_changed_fields=True,
        include_unknown_roles=True,
    )

    updated_ids = {sid for _src, sid in report.job_postings_updated}
    assert updated_ids == {"u2", "u3", "u4"}
    assert core_repo.job_postings[("greenhouse", "u1")]["experience_level"] == "not_specified"
    assert core_repo.job_postings[("greenhouse", "u2")]["experience_level"] == "mid"
    assert core_repo.job_postings[("greenhouse", "u3")]["experience_level"] == "internship"
    assert core_repo.job_postings[("greenhouse", "u4")]["experience_level"] == "senior"
    assert core_repo.job_postings[("greenhouse", "u4")]["experience_classifier_version"] == CLASSIFIER_VERSION


def test_classification_error_rejects_record_instead_of_silently_inserting(monkeypatch) -> None:
    t0 = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    core_repo = InMemoryCoreRepository(supports_job_url=True)
    core_repo.staging_rows = [
        StagingRowInput(
            1, "greenhouse", "bad1",
            {"title": "Engineer", "company": "AcmeTech", "description": "Python role", "skills": ["Python"]},
            t0, "validated",
        )
    ]

    def _boom(_title, _desc):
        raise RuntimeError("Simulated classifier failure")

    monkeypatch.setattr("app.core_loader.loader.classify_experience", _boom)
    report = CoreLoader(core_repo).run(dry_run=False, include_unknown_roles=True)
    assert len(report.job_postings_inserted) == 0
    assert len(report.mapping_errors) == 1
    assert "RuntimeError" in report.mapping_errors[0].reason


def test_psycopg_repository_persists_experience_columns_when_supported() -> None:
    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    # supports_job_url_column -> True; get_missing_experience_columns -> all 7 present; RETURNING job_id
    mock_cur.fetchone.return_value = (True,)
    mock_cur.fetchall.side_effect = [
        [(c,) for c in EXPECTED_EXPERIENCE_COLUMNS],
        [("greenhouse", "p1", 77)],
    ]

    payload = {
        "source_name": "greenhouse",
        "source_job_id": "p1",
        "dedup_hash": "abc",
        "title": "Engineer",
        "description": "0-1 years of experience",
        "company_id": 1,
        "location_id": 2,
        "technology_role": "Backend Engineering",
        "employment_type": "Full-time",
        "work_mode": "remote",
        "posted_date": None,
        "salary_min": None,
        "salary_max": None,
        "salary_currency": None,
        "salary_period": "unknown",
        "job_url": "https://example.com/p1",
        "experience_level": "fresher",
        "experience_classification_status": "confirmed",
        "experience_required_years_min": None,
        "experience_required_years_max": None,
        "experience_classification_reason": "Confirmed zero-exp",
        "experience_evidence": "0-1 years of experience",
        "experience_classifier_version": "v1.0.0",
    }

    repo = PsycopgCoreRepository(mock_conn)
    res = repo.insert_job_postings_batch([payload])
    assert res == {("greenhouse", "p1"): 77}
    sql_batch, params_batch = mock_cur.execute.call_args_list[-1][0]
    for col in EXPECTED_EXPERIENCE_COLUMNS:
        assert col in sql_batch
    assert params_batch[-7:] == (
        "fresher",
        "confirmed",
        None,
        None,
        "Confirmed zero-exp",
        "0-1 years of experience",
        "v1.0.0",
    )

    # Singular insert_job_posting uses identical column/parameter mapping and preserves NULLs
    mock_cur.fetchone.side_effect = [(88,)]
    singular_id = repo.insert_job_posting(payload)
    assert singular_id == 88
    sql_single, params_single = mock_cur.execute.call_args_list[-1][0]
    for col in EXPECTED_EXPERIENCE_COLUMNS:
        assert col in sql_single
    assert params_single[-7:] == params_batch[-7:]


def test_schema_detection_all_seven_partial_missing_errors_and_caching() -> None:
    # 1. All 7 present + cached
    c1, cur1 = MagicMock(), MagicMock()
    c1.cursor.return_value.__enter__.return_value = cur1
    cur1.fetchall.return_value = [(c,) for c in EXPECTED_EXPERIENCE_COLUMNS]
    r1 = PsycopgCoreRepository(c1)
    assert r1.get_missing_experience_columns() == ()
    assert r1.supports_experience_columns() is True
    assert r1.supports_experience_columns() is True
    assert cur1.execute.call_count == 1

    # 2. Only experience_level present (6 missing)
    c2, cur2 = MagicMock(), MagicMock()
    c2.cursor.return_value.__enter__.return_value = cur2
    cur2.fetchall.return_value = [("experience_level",)]
    r2 = PsycopgCoreRepository(c2)
    assert r2.supports_experience_columns() is False
    assert r2.get_missing_experience_columns() == EXPECTED_EXPERIENCE_COLUMNS[1:]

    # 3. 6 columns present (1 missing)
    c3, cur3 = MagicMock(), MagicMock()
    c3.cursor.return_value.__enter__.return_value = cur3
    cur3.fetchall.return_value = [(c,) for c in EXPECTED_EXPERIENCE_COLUMNS[:-1]]
    r3 = PsycopgCoreRepository(c3)
    assert r3.supports_experience_columns() is False
    assert r3.get_missing_experience_columns() == ("experience_classifier_version",)

    # 4. All 7 missing
    c4, cur4 = MagicMock(), MagicMock()
    c4.cursor.return_value.__enter__.return_value = cur4
    cur4.fetchall.return_value = []
    r4 = PsycopgCoreRepository(c4)
    assert r4.supports_experience_columns() is False
    assert r4.get_missing_experience_columns() == EXPECTED_EXPERIENCE_COLUMNS

    # 5. Permission / connection failures are NOT masked as missing columns
    for exc in (PermissionError("permission denied"), ConnectionError("db unreachable")):
        c_err, cur_err = MagicMock(), MagicMock()
        c_err.cursor.return_value.__enter__.return_value = cur_err
        cur_err.execute.side_effect = exc
        r_err = PsycopgCoreRepository(c_err)
        with pytest.raises(type(exc)):
            r_err.supports_experience_columns()


def test_core_loader_incomplete_schema_raises_actionable_error_and_allows_explicit_legacy() -> None:
    t0 = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)

    class _PartialSchemaRepo(InMemoryCoreRepository):
        def get_missing_experience_columns(self) -> tuple[str, ...]:
            return ("experience_evidence", "experience_classifier_version")

    repo = _PartialSchemaRepo(supports_job_url=True)
    repo.staging_rows = [
        StagingRowInput(
            1, "greenhouse", "x1",
            {"title": "Engineer", "company": "AcmeTech", "description": "0-1 years of experience.", "skills": ["Python"]},
            t0, "validated",
        )
    ]

    with pytest.raises(RuntimeError, match="experience_evidence, experience_classifier_version"):
        CoreLoader(repo).run(dry_run=False, include_unknown_roles=True)
    assert len(repo.job_postings) == 0

    # Explicit legacy mode skips experience classification intentionally
    legacy_report = CoreLoader(repo).run(
        dry_run=False,
        include_unknown_roles=True,
        require_experience_classification=False,
    )
    assert len(legacy_report.job_postings_inserted) == 1
    assert "experience_level" not in repo.job_postings[("greenhouse", "x1")]


def test_singular_insert_rejects_experience_fields_on_incomplete_schema_and_supports_legacy_payload() -> None:
    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_cur.fetchone.side_effect = [(99,)]
    mock_cur.fetchall.return_value = [("experience_level",)]

    repo = PsycopgCoreRepository(mock_conn)
    with pytest.raises(RuntimeError, match="experience_classification_status"):
        repo.insert_job_posting(
            {
                "source_name": "greenhouse",
                "source_job_id": "s1",
                "dedup_hash": "d1",
                "title": "Engineer",
                "description": "desc",
                "company_id": 1,
                "location_id": 1,
                "technology_role": "Backend",
                "employment_type": "Full-time",
                "work_mode": "remote",
                "posted_date": None,
                "salary_min": None,
                "salary_max": None,
                "salary_currency": None,
                "salary_period": "unknown",
                "experience_level": "fresher",
                "experience_classification_status": "confirmed",
            }
        )

    # Legacy payload without experience_level executes cleanly without referencing experience columns
    legacy_id = repo.insert_job_posting(
        {
            "source_name": "greenhouse",
            "source_job_id": "s2",
            "dedup_hash": "d2",
            "title": "Engineer",
            "description": "desc",
            "company_id": 1,
            "location_id": 1,
            "technology_role": "Backend",
            "employment_type": "Full-time",
            "work_mode": "remote",
            "posted_date": None,
            "salary_min": None,
            "salary_max": None,
            "salary_currency": None,
            "salary_period": "unknown",
        }
    )
    assert legacy_id == 99
    sql_legacy = mock_cur.execute.call_args_list[-1][0][0]
    assert "experience_level" not in sql_legacy
