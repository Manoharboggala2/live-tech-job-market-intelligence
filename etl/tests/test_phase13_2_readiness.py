"""Offline tests for Phase 13.2 URL persistence compatibility and 3-way skill taxonomy."""

from datetime import datetime, timezone

from app.core_loader.loader import CoreLoader
from app.core_loader.models import StagingRowInput
from app.core_loader.repository import InMemoryCoreRepository
from app.transformers.skills import SkillClassificationOutcome, classify_single_tag, classify_skill_tags


def test_skill_taxonomy_three_way_classification() -> None:
    tech = classify_single_tag("python3")
    assert tech.outcome == SkillClassificationOutcome.TECHNICAL_SKILL
    assert tech.canonical_name == "Python"

    industry = classify_single_tag("fintech")
    assert industry.outcome == SkillClassificationOutcome.NON_TECHNICAL_TAG
    assert industry.reason == "industry_category"

    biz = classify_single_tag("Inside Sales")
    assert biz.outcome == SkillClassificationOutcome.NON_TECHNICAL_TAG
    assert biz.reason == "business_function"

    ambig = classify_single_tag("Charm Engineering")
    assert ambig.outcome == SkillClassificationOutcome.AMBIGUOUS_REVIEW
    assert ambig.canonical_name is None

    batch = classify_skill_tags(["Python", "fintech", "Inside Sales", "Charm Engineering", "python3"])
    assert batch.technical_skills == ["Python"]
    assert batch.excluded_tags == [("fintech", "industry_category"), ("Inside Sales", "business_function")]
    assert batch.ambiguous_tags == [("Charm Engineering", "unclassified_tag_requires_review")]
    assert batch.duplicate_tags == ["python3"]


def test_core_loader_preserves_urls_and_handles_missing_url_and_schema_compat() -> None:
    repo_without_col = InMemoryCoreRepository(
        [
            StagingRowInput(
                stg_id=1,
                source_name="remotive",
                source_job_id="r-1",
                raw_payload={
                    "title": "Python Engineer",
                    "company_name": "Acme",
                    "url": "https://remotive.com/remote-jobs/1",
                    "tags": ["Python", "fintech", "Commercial Fast Track"],
                    "description": "Uses Kubernetes and Docker in description only.",
                },
                fetched_at=datetime.now(timezone.utc),
                status="validated",
            ),
            StagingRowInput(
                stg_id=2,
                source_name="arbeitnow",
                source_job_id="a-1",
                raw_payload={
                    "title": "Go Engineer",
                    "company_name": "Beta",
                    # missing url
                },
                fetched_at=datetime.now(timezone.utc),
                status="validated",
            ),
        ],
        supports_job_url=False,
    )

    dry_report = CoreLoader(repo_without_col).run(dry_run=True)
    assert dry_report.core_url_column_available is False
    assert dry_report.urls_preserved_in_staging == 1
    assert dry_report.urls_missing == 1
    assert dry_report.job_postings_inserted[0].job_url == "https://remotive.com/remote-jobs/1"
    assert dry_report.job_postings_inserted[1].job_url is None
    # Ambiguous tag must NOT become a canonical skill
    assert dry_report.skills_inserted == ["Python"]
    assert dry_report.ambiguous_skill_tags == [("Commercial Fast Track", "unclassified_tag_requires_review")]
    assert dry_report.excluded_skill_tags == [("fintech", "industry_category")]

    # Live write when schema column is absent must NOT include job_url in insert payload
    live_no_col = CoreLoader(repo_without_col).run(dry_run=False)
    assert len(live_no_col.job_postings_inserted) == 2
    assert "job_url" not in repo_without_col.job_postings[("remotive", "r-1")]

    # Live write when proposed migration IS applied includes job_url
    repo_with_col = InMemoryCoreRepository(
        repo_without_col.staging_rows,
        supports_job_url=True,
    )
    live_with_col = CoreLoader(repo_with_col).run(dry_run=False)
    assert live_with_col.core_url_column_available is True
    assert repo_with_col.job_postings[("remotive", "r-1")]["job_url"] == "https://remotive.com/remote-jobs/1"
    assert repo_with_col.job_postings[("arbeitnow", "a-1")]["job_url"] is None
