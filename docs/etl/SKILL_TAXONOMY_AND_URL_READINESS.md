# Skill Taxonomy & Canonical URL Readiness

Phase 13.2 documentation for deterministic 3-way skill classification and canonical `job_url` persistence.

## 1. Proposed `job_url` Migration
- File: [sql/postgresql/09_migrations/001_add_job_url_to_job_postings.sql](../../sql/postgresql/09_migrations/001_add_job_url_to_job_postings.sql) *(proposed only; not executed)*.
- Adds nullable `job_url TEXT` + scheme check (`^https?://`) to `job_postings` without altering `uq_job_source (source_name, source_job_id)`.
- `PsycopgCoreRepository.supports_job_url_column()` inspects `information_schema.columns` so `CoreLoader` never writes to a nonexistent column before migration approval.

## 2. Three-Way Skill Classification (`etl/app/transformers/skills.py`)
1. `technical_skill`: Canonicalized technical skills in `_CANONICAL_ALIASES` (mapped into `skills` and `job_skills`).
2. `non_technical_tag`: Industries (`fintech`, `retail`, `financial services`, `insurance`, `saas`, etc.), business functions (`Inside Sales`, `social media`, `advertising`, `Alliances`, etc.), generic/non-engineering tags, overlong phrases, and numeric-only tags (excluded from `skills`).
3. `ambiguous_review`: Unrecognized tags (e.g., `Commercial Fast Track`, `Charm Engineering`, `Excellence Engineering`) held out of `skills` and surfaced in `CoreLoadReport.ambiguous_skill_tags` for manual taxonomy review.
