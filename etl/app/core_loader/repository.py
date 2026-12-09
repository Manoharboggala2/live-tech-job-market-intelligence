"""Core repository abstractions for read-only dry-run and transactional writes."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from app.core_loader.models import (
    ExistingCompany,
    ExistingJobState,
    ExistingLocation,
    ExistingSkill,
    StagingRowInput,
)

EXPECTED_EXPERIENCE_COLUMNS: tuple[str, ...] = (
    "experience_level",
    "experience_classification_status",
    "experience_required_years_min",
    "experience_required_years_max",
    "experience_classification_reason",
    "experience_evidence",
    "experience_classifier_version",
)


class CoreRepository(ABC):
    """Data-access contract for reading staging/core state and writing core entities."""

    @abstractmethod
    def fetch_staging_rows(self, limit: int | None = None) -> list[StagingRowInput]:
        """Fetch staging rows ordered by stg_id."""

    @abstractmethod
    def fetch_existing_companies(self) -> dict[str, ExistingCompany]:
        """Return existing companies keyed by normalized_name."""

    @abstractmethod
    def fetch_existing_locations(
        self,
    ) -> dict[tuple[str | None, str | None, str | None, str | None, str], ExistingLocation]:
        """Return existing locations keyed by (country_code, country_name, city, region, classification)."""

    @abstractmethod
    def fetch_existing_skills(self) -> dict[str, ExistingSkill]:
        """Return existing skills keyed by lowercase skill name."""

    @abstractmethod
    def fetch_existing_job_keys(self) -> set[tuple[str, str]]:
        """Return existing (source_name, source_job_id) pairs in job_postings."""

    @abstractmethod
    def fetch_existing_dedup_hashes(self) -> dict[str, tuple[str, str]]:
        """Return existing dedup_hash -> (source_name, source_job_id) in job_postings."""

    @abstractmethod
    def supports_job_url_column(self) -> bool:
        """Return True if `job_postings.job_url` exists in the target schema."""

    @abstractmethod
    def insert_company(self, name: str, normalized_name: str, website_url: str | None = None) -> int:
        """Insert a company and return its company_id."""

    @abstractmethod
    def insert_location(
        self,
        raw_location: str | None,
        country_code: str | None,
        country_name: str | None,
        city: str | None,
        region: str | None,
        classification: str,
    ) -> int:
        """Insert a location and return its location_id."""

    @abstractmethod
    def insert_skill(self, name: str, category: str | None = None) -> int:
        """Insert a canonical skill and return its skill_id."""

    @abstractmethod
    def insert_job_posting(self, payload: dict[str, Any]) -> int:
        """Insert a canonical job posting and return its job_id."""

    @abstractmethod
    def insert_job_skill(self, job_id: int, skill_id: int, confidence: Decimal) -> None:
        """Insert a job_skills association."""

    def insert_job_postings_batch(
        self, payloads: list[dict[str, Any]], *, batch_size: int = 250
    ) -> dict[tuple[str, str], int]:
        """Batch-insert job postings and return (source_name, source_job_id) -> job_id."""
        result: dict[tuple[str, str], int] = {}
        for payload in payloads:
            key = (payload["source_name"], payload["source_job_id"])
            result[key] = self.insert_job_posting(payload)
        return result

    def insert_job_skills_bulk(
        self, rows: list[tuple[int, int, Decimal]], *, batch_size: int = 1000
    ) -> None:
        """Batch-insert (job_id, skill_id, confidence) associations."""
        for job_id, skill_id, confidence in rows:
            self.insert_job_skill(job_id, skill_id, confidence)

    @abstractmethod
    def fetch_existing_job_states(self) -> dict[tuple[str, str], ExistingJobState]:
        """Return (source_name, source_job_id) -> ExistingJobState for lifecycle tracking."""

    @abstractmethod
    def refresh_job_observations_batch(
        self, updates: list[tuple[int, datetime, bool]]
    ) -> None:
        """Batch-update (job_id, last_seen_at, reactivate) for re-observed jobs."""

    @abstractmethod
    def expire_jobs_batch(
        self, job_ids: list[int], *, expired_at: datetime | None = None
    ) -> int:
        """Batch-deactivate active jobs by job_id (is_active = FALSE) and return updated count."""

    def supports_lifecycle_columns(self) -> bool:
        """Return True if optional lifecycle tracking columns exist on `job_postings`."""
        return False

    def get_missing_experience_columns(self) -> tuple[str, ...]:
        """Return any missing Migration 004 experience columns on `job_postings`."""
        return EXPECTED_EXPERIENCE_COLUMNS

    def supports_experience_columns(self) -> bool:
        """Return True only when all seven Migration 004 experience columns exist on `job_postings`."""
        return len(self.get_missing_experience_columns()) == 0

    def update_existing_jobs_batch(
        self, updates: list[dict[str, Any]], *, batch_size: int = 250
    ) -> None:
        """Batch-update changed metadata on existing jobs while preserving first_seen_at."""
        return None

    def increment_missing_runs_batch(
        self, updates: list[tuple[int, int, datetime]], *, batch_size: int = 500
    ) -> None:
        """Batch-update consecutive_missing_runs for active jobs missing from a complete source run."""
        return None


class InMemoryCoreRepository(CoreRepository):
    """In-memory repository for deterministic offline unit tests."""

    def __init__(
        self,
        staging_rows: list[StagingRowInput] | None = None,
        *,
        supports_job_url: bool = False,
    ) -> None:
        self.staging_rows = staging_rows or []
        self._supports_job_url = supports_job_url
        self.companies: dict[str, ExistingCompany] = {}
        self.locations: dict[tuple[str | None, str | None, str | None, str | None, str], ExistingLocation] = {}
        self.skills: dict[str, ExistingSkill] = {}
        self.job_postings: dict[tuple[str, str], dict[str, Any]] = {}
        self.job_skills: set[tuple[int, int]] = set()
        self._seq = {"company": 0, "location": 0, "skill": 0, "job": 0}

    def fetch_staging_rows(self, limit: int | None = None) -> list[StagingRowInput]:
        rows = sorted(self.staging_rows, key=lambda r: r.stg_id)
        return rows[:limit] if limit is not None else rows

    def fetch_existing_companies(self) -> dict[str, ExistingCompany]:
        return dict(self.companies)

    def fetch_existing_locations(
        self,
    ) -> dict[tuple[str | None, str | None, str | None, str | None, str], ExistingLocation]:
        return dict(self.locations)

    def fetch_existing_skills(self) -> dict[str, ExistingSkill]:
        return dict(self.skills)

    def fetch_existing_job_keys(self) -> set[tuple[str, str]]:
        return set(self.job_postings.keys())

    def fetch_existing_dedup_hashes(self) -> dict[str, tuple[str, str]]:
        return {
            v["dedup_hash"]: k
            for k, v in self.job_postings.items()
            if v.get("dedup_hash")
        }

    def supports_job_url_column(self) -> bool:
        return self._supports_job_url

    def insert_company(self, name: str, normalized_name: str, website_url: str | None = None) -> int:
        self._seq["company"] += 1
        cid = self._seq["company"]
        self.companies[normalized_name] = ExistingCompany(cid, name, normalized_name)
        return cid

    def insert_location(
        self,
        raw_location: str | None,
        country_code: str | None,
        country_name: str | None,
        city: str | None,
        region: str | None,
        classification: str,
    ) -> int:
        self._seq["location"] += 1
        lid = self._seq["location"]
        key = (country_code, country_name, city, region, classification)
        self.locations[key] = ExistingLocation(lid, country_code, country_name, city, region, classification)
        return lid

    def insert_skill(self, name: str, category: str | None = None) -> int:
        max_existing = max((s.skill_id for s in self.skills.values()), default=0)
        self._seq["skill"] = max(self._seq["skill"], max_existing) + 1
        sid = self._seq["skill"]
        self.skills[name.lower()] = ExistingSkill(sid, name, category)
        return sid

    def insert_job_posting(self, payload: dict[str, Any]) -> int:
        self._seq["job"] += 1
        jid = self._seq["job"]
        key = (payload["source_name"], payload["source_job_id"])
        seen_at = payload.get("last_seen_at") or datetime.now(timezone.utc)
        self.job_postings[key] = {
            "first_seen_at": payload.get("first_seen_at") or seen_at,
            "last_seen_at": seen_at,
            "is_active": payload.get("is_active", True),
            "consecutive_missing_runs": 0,
            "expired_at": None,
            "last_lifecycle_event": "insert",
            "last_lifecycle_at": seen_at,
            **payload,
            "job_id": jid,
        }
        return jid

    def insert_job_skill(self, job_id: int, skill_id: int, confidence: Decimal) -> None:
        self.job_skills.add((job_id, skill_id))

    def insert_job_postings_batch(
        self, payloads: list[dict[str, Any]], *, batch_size: int = 250
    ) -> dict[tuple[str, str], int]:
        result: dict[tuple[str, str], int] = {}
        for i in range(0, len(payloads), max(1, batch_size)):
            for payload in payloads[i : i + max(1, batch_size)]:
                key = (payload["source_name"], payload["source_job_id"])
                if key in self.job_postings:
                    result[key] = self.job_postings[key]["job_id"]
                else:
                    result[key] = self.insert_job_posting(payload)
        return result

    def insert_job_skills_bulk(
        self, rows: list[tuple[int, int, Decimal]], *, batch_size: int = 1000
    ) -> None:
        for i in range(0, len(rows), max(1, batch_size)):
            for job_id, skill_id, _conf in rows[i : i + max(1, batch_size)]:
                self.job_skills.add((job_id, skill_id))

    def supports_lifecycle_columns(self) -> bool:
        return True

    def get_missing_experience_columns(self) -> tuple[str, ...]:
        return ()

    def supports_experience_columns(self) -> bool:
        return True

    def fetch_existing_job_states(self) -> dict[tuple[str, str], ExistingJobState]:
        states: dict[tuple[str, str], ExistingJobState] = {}
        for key, v in self.job_postings.items():
            states[key] = ExistingJobState(
                job_id=v["job_id"],
                source_name=key[0],
                source_job_id=key[1],
                last_seen_at=v.get("last_seen_at") or datetime.now(timezone.utc),
                is_active=bool(v.get("is_active", True)),
                dedup_hash=v.get("dedup_hash"),
                title=v.get("title"),
                description=v.get("description"),
                company_id=v.get("company_id"),
                location_id=v.get("location_id"),
                technology_role=v.get("technology_role"),
                employment_type=v.get("employment_type"),
                work_mode=v.get("work_mode"),
                posted_date=v.get("posted_date"),
                salary_min=v.get("salary_min"),
                salary_max=v.get("salary_max"),
                salary_currency=v.get("salary_currency"),
                salary_period=v.get("salary_period"),
                job_url=v.get("job_url"),
                first_seen_at=v.get("first_seen_at"),
                consecutive_missing_runs=int(v.get("consecutive_missing_runs", 0)),
                expired_at=v.get("expired_at"),
                experience_level=v.get("experience_level"),
                experience_classification_status=v.get("experience_classification_status"),
                experience_required_years_min=v.get("experience_required_years_min"),
                experience_required_years_max=v.get("experience_required_years_max"),
                experience_classification_reason=v.get("experience_classification_reason"),
                experience_evidence=v.get("experience_evidence"),
                experience_classifier_version=v.get("experience_classifier_version"),
            )
        return states

    def update_existing_jobs_batch(
        self, updates: list[dict[str, Any]], *, batch_size: int = 250
    ) -> None:
        by_id = {v["job_id"]: v for v in self.job_postings.values()}
        for upd in updates:
            row = by_id.get(upd["job_id"])
            if row is None:
                continue
            for field_name in (
                "title",
                "description",
                "company_id",
                "location_id",
                "technology_role",
                "employment_type",
                "work_mode",
                "posted_date",
                "salary_min",
                "salary_max",
                "salary_currency",
                "salary_period",
                "job_url",
                "dedup_hash",
                "experience_level",
                "experience_classification_status",
                "experience_required_years_min",
                "experience_required_years_max",
                "experience_classification_reason",
                "experience_evidence",
                "experience_classifier_version",
            ):
                if field_name in upd:
                    row[field_name] = upd[field_name]
            seen_at = upd["last_seen_at"]
            prev_seen = row.get("last_seen_at")
            if prev_seen is None or seen_at > prev_seen:
                row["last_seen_at"] = seen_at
            if upd.get("reactivate"):
                row["is_active"] = True
                row["expired_at"] = None
            row["consecutive_missing_runs"] = 0
            row["last_lifecycle_event"] = "reactivate" if upd.get("reactivate") else "update"
            row["last_lifecycle_at"] = seen_at

    def refresh_job_observations_batch(
        self, updates: list[tuple[int, datetime, bool]]
    ) -> None:
        by_id = {v["job_id"]: v for v in self.job_postings.values()}
        for job_id, seen_at, reactivate in updates:
            row = by_id.get(job_id)
            if row is None:
                continue
            prev_seen = row.get("last_seen_at")
            if prev_seen is None or seen_at > prev_seen:
                row["last_seen_at"] = seen_at
            if reactivate:
                row["is_active"] = True
                row["expired_at"] = None
            row["consecutive_missing_runs"] = 0
            row["last_lifecycle_event"] = "reactivate" if reactivate else "refresh"
            row["last_lifecycle_at"] = seen_at

    def increment_missing_runs_batch(
        self, updates: list[tuple[int, int, datetime]], *, batch_size: int = 500
    ) -> None:
        by_id = {v["job_id"]: v for v in self.job_postings.values()}
        for job_id, missing_count, checked_at in updates:
            row = by_id.get(job_id)
            if row is None:
                continue
            row["consecutive_missing_runs"] = missing_count
            row["last_lifecycle_event"] = "missing_complete_run"
            row["last_lifecycle_at"] = checked_at

    def expire_jobs_batch(
        self, job_ids: list[int], *, expired_at: datetime | None = None
    ) -> int:
        if not job_ids:
            return 0
        target = set(job_ids)
        ts = expired_at or datetime.now(timezone.utc)
        updated = 0
        for row in self.job_postings.values():
            if row["job_id"] in target and row.get("is_active", True):
                row["is_active"] = False
                row["expired_at"] = row.get("expired_at") or ts
                row["last_lifecycle_event"] = "expired"
                row["last_lifecycle_at"] = ts
                updated += 1
        return updated


class PsycopgCoreRepository(CoreRepository):
    """PostgreSQL CoreRepository using psycopg3 (supports read-only dry-run and transactional writes)."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn
        self._supports_job_url_cached: bool | None = None
        self._supports_lifecycle_cached: bool | None = None
        self._missing_experience_cached: tuple[str, ...] | None = None

    def fetch_staging_rows(self, limit: int | None = None) -> list[StagingRowInput]:
        sql = (
            "SELECT stg_id, source_name, source_job_id, raw_payload, fetched_at, status "
            "FROM stg_job_postings ORDER BY stg_id"
        )
        params: tuple[Any, ...] = ()
        if limit is not None:
            sql += " LIMIT %s"
            params = (limit,)
        with self._conn.cursor() as cur:
            cur.execute(sql, params)
            return [
                StagingRowInput(
                    stg_id=r[0],
                    source_name=r[1],
                    source_job_id=r[2],
                    raw_payload=r[3],
                    fetched_at=r[4],
                    status=r[5],
                )
                for r in cur.fetchall()
            ]

    def fetch_existing_companies(self) -> dict[str, ExistingCompany]:
        with self._conn.cursor() as cur:
            cur.execute("SELECT company_id, name, normalized_name FROM companies")
            return {
                r[2]: ExistingCompany(company_id=r[0], name=r[1], normalized_name=r[2])
                for r in cur.fetchall()
            }

    def fetch_existing_locations(
        self,
    ) -> dict[tuple[str | None, str | None, str | None, str | None, str], ExistingLocation]:
        with self._conn.cursor() as cur:
            cur.execute(
                "SELECT location_id, country_code, country_name, city, region, classification FROM locations"
            )
            result: dict[tuple[str | None, str | None, str | None, str | None, str], ExistingLocation] = {}
            for lid, cc, cn, city, reg, cls in cur.fetchall():
                cc_clean = cc.strip() if isinstance(cc, str) else cc
                result[(cc_clean, cn, city, reg, cls)] = ExistingLocation(
                    lid, cc_clean, cn, city, reg, cls
                )
            return result

    def fetch_existing_skills(self) -> dict[str, ExistingSkill]:
        with self._conn.cursor() as cur:
            cur.execute("SELECT skill_id, name, category FROM skills")
            return {
                r[1].lower(): ExistingSkill(skill_id=r[0], name=r[1], category=r[2])
                for r in cur.fetchall()
            }

    def fetch_existing_job_keys(self) -> set[tuple[str, str]]:
        with self._conn.cursor() as cur:
            cur.execute("SELECT source_name, source_job_id FROM job_postings")
            return {(r[0], r[1]) for r in cur.fetchall()}

    def fetch_existing_dedup_hashes(self) -> dict[str, tuple[str, str]]:
        with self._conn.cursor() as cur:
            cur.execute(
                "SELECT dedup_hash, source_name, source_job_id FROM job_postings "
                "WHERE dedup_hash IS NOT NULL"
            )
            return {r[0]: (r[1], r[2]) for r in cur.fetchall()}

    def supports_job_url_column(self) -> bool:
        if self._supports_job_url_cached is not None:
            return self._supports_job_url_cached
        with self._conn.cursor() as cur:
            cur.execute(
                "SELECT EXISTS ("
                "  SELECT 1 FROM information_schema.columns "
                "  WHERE table_schema = 'public' AND table_name = 'job_postings' AND column_name = 'job_url'"
                ")"
            )
            self._supports_job_url_cached = bool(cur.fetchone()[0])
            return self._supports_job_url_cached

    def insert_company(self, name: str, normalized_name: str, website_url: str | None = None) -> int:
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO companies (name, normalized_name, website_url) "
                "VALUES (%s, %s, %s) "
                "ON CONFLICT (normalized_name) DO UPDATE SET name = companies.name "
                "RETURNING company_id",
                (name[:200], normalized_name[:200], website_url),
            )
            return cur.fetchone()[0]

    def insert_location(
        self,
        raw_location: str | None,
        country_code: str | None,
        country_name: str | None,
        city: str | None,
        region: str | None,
        classification: str,
    ) -> int:
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO locations (raw_location, country_code, country_name, city, region, classification) "
                "VALUES (%s, %s, %s, %s, %s, %s) RETURNING location_id",
                (
                    raw_location[:400] if raw_location else None,
                    country_code,
                    country_name[:100] if country_name else None,
                    city[:100] if city else None,
                    region[:100] if region else None,
                    classification,
                ),
            )
            return cur.fetchone()[0]

    def insert_skill(self, name: str, category: str | None = None) -> int:
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO skills (name, category) VALUES (%s, %s) "
                "ON CONFLICT (name) DO UPDATE SET name = skills.name RETURNING skill_id",
                (name[:100], category),
            )
            return cur.fetchone()[0]

    @staticmethod
    def _build_job_insert_columns_and_params(
        payload: dict[str, Any],
        *,
        include_url: bool,
        include_exp: bool,
    ) -> tuple[list[str], list[Any]]:
        col_list = [
            "source_name",
            "source_job_id",
            "dedup_hash",
            "title",
            "description",
            "company_id",
            "location_id",
            "technology_role",
            "employment_type",
            "work_mode",
            "posted_date",
            "salary_min",
            "salary_max",
            "salary_currency",
            "salary_period",
        ]
        params: list[Any] = [
            payload["source_name"],
            payload["source_job_id"],
            payload["dedup_hash"],
            payload["title"][:300],
            payload["description"],
            payload["company_id"],
            payload["location_id"],
            payload["technology_role"][:100],
            payload["employment_type"][:50],
            payload["work_mode"],
            payload["posted_date"],
            payload["salary_min"],
            payload["salary_max"],
            payload["salary_currency"],
            payload["salary_period"],
        ]
        if include_url:
            col_list.append("job_url")
            params.append(payload.get("job_url"))
        if include_exp:
            col_list.extend(EXPECTED_EXPERIENCE_COLUMNS)
            params.extend(
                [
                    payload["experience_level"],
                    payload["experience_classification_status"],
                    payload.get("experience_required_years_min"),
                    payload.get("experience_required_years_max"),
                    payload.get("experience_classification_reason"),
                    payload.get("experience_evidence"),
                    payload.get("experience_classifier_version"),
                ]
            )
        return col_list, params

    def insert_job_posting(self, payload: dict[str, Any]) -> int:
        include_url = "job_url" in payload and self.supports_job_url_column()
        include_exp = "experience_level" in payload
        if include_exp:
            missing = self.get_missing_experience_columns()
            if missing:
                raise RuntimeError(
                    "Cannot persist experience classification on insert_job_posting; "
                    f"missing job_postings columns: {', '.join(missing)}"
                )
        col_list, params = self._build_job_insert_columns_and_params(
            payload, include_url=include_url, include_exp=include_exp
        )
        cols = ", ".join(col_list)
        row_ph = "(" + ", ".join(["%s"] * len(col_list)) + ")"
        with self._conn.cursor() as cur:
            cur.execute(
                f"INSERT INTO job_postings ({cols}) VALUES {row_ph} "
                "ON CONFLICT (source_name, source_job_id) DO NOTHING "
                "RETURNING job_id",
                tuple(params),
            )
            row = cur.fetchone()
            if row is not None:
                return row[0]
            cur.execute(
                "SELECT job_id FROM job_postings WHERE source_name = %s AND source_job_id = %s",
                (payload["source_name"], payload["source_job_id"]),
            )
            return cur.fetchone()[0]

    def insert_job_skill(self, job_id: int, skill_id: int, confidence: Decimal) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO job_skills (job_id, skill_id, confidence) VALUES (%s, %s, %s) "
                "ON CONFLICT (job_id, skill_id) DO NOTHING",
                (job_id, skill_id, confidence),
            )

    def insert_job_skills_batch(
        self, job_id: int, skill_ids: list[int], confidence: Decimal
    ) -> None:
        if not skill_ids:
            return
        self.insert_job_skills_bulk([(job_id, sid, confidence) for sid in skill_ids])

    def insert_job_postings_batch(
        self, payloads: list[dict[str, Any]], *, batch_size: int = 250
    ) -> dict[tuple[str, str], int]:
        if not payloads:
            return {}
        chunk_size = max(1, batch_size)
        has_url_col = self.supports_job_url_column()
        wants_exp = any("experience_level" in p for p in payloads)
        if wants_exp:
            missing_exp = self.get_missing_experience_columns()
            if missing_exp:
                raise RuntimeError(
                    "Cannot persist experience classification on insert_job_postings_batch; "
                    f"missing job_postings columns: {', '.join(missing_exp)}"
                )
        has_exp_col = wants_exp
        result: dict[tuple[str, str], int] = {}

        for start in range(0, len(payloads), chunk_size):
            chunk = payloads[start : start + chunk_size]
            include_url = has_url_col and all("job_url" in p for p in chunk)
            include_exp = has_exp_col and all("experience_level" in p for p in chunk)

            col_list: list[str] = []
            params: list[Any] = []
            for idx, p in enumerate(chunk):
                c_list, p_vals = self._build_job_insert_columns_and_params(
                    p, include_url=include_url, include_exp=include_exp
                )
                if idx == 0:
                    col_list = c_list
                params.extend(p_vals)
            cols = ", ".join(col_list)
            row_ph = "(" + ", ".join(["%s"] * len(col_list)) + ")"

            values_sql = ", ".join([row_ph] * len(chunk))

            sql = (
                f"INSERT INTO job_postings ({cols}) VALUES {values_sql} "
                "ON CONFLICT (source_name, source_job_id) DO NOTHING "
                "RETURNING source_name, source_job_id, job_id"
            )
            with self._conn.cursor() as cur:
                cur.execute(sql, tuple(params))
                for s_name, s_jid, jid in cur.fetchall():
                    result[(s_name, s_jid)] = jid

                missing = [
                    (p["source_name"], p["source_job_id"])
                    for p in chunk
                    if (p["source_name"], p["source_job_id"]) not in result
                ]
                if missing:
                    pair_ph = ", ".join(["(%s, %s)"] * len(missing))
                    pair_params = [val for pair in missing for val in pair]
                    cur.execute(
                        f"SELECT source_name, source_job_id, job_id FROM job_postings "
                        f"WHERE (source_name, source_job_id) IN ({pair_ph})",
                        tuple(pair_params),
                    )
                    for s_name, s_jid, jid in cur.fetchall():
                        result[(s_name, s_jid)] = jid
        return result

    def insert_job_skills_bulk(
        self, rows: list[tuple[int, int, Decimal]], *, batch_size: int = 1000
    ) -> None:
        if not rows:
            return
        chunk_size = max(1, batch_size)
        for start in range(0, len(rows), chunk_size):
            chunk = rows[start : start + chunk_size]
            values_sql = ", ".join(["(%s, %s, %s)"] * len(chunk))
            params = [val for row in chunk for val in row]
            with self._conn.cursor() as cur:
                cur.execute(
                    f"INSERT INTO job_skills (job_id, skill_id, confidence) VALUES {values_sql} "
                    "ON CONFLICT (job_id, skill_id) DO NOTHING",
                    tuple(params),
                )

    def supports_lifecycle_columns(self) -> bool:
        if self._supports_lifecycle_cached is not None:
            return self._supports_lifecycle_cached
        with self._conn.cursor() as cur:
            cur.execute(
                "SELECT EXISTS ("
                "  SELECT 1 FROM information_schema.columns "
                "  WHERE table_schema = current_schema() AND table_name = 'job_postings' "
                "    AND column_name = 'consecutive_missing_runs'"
                ")"
            )
            self._supports_lifecycle_cached = bool(cur.fetchone()[0])
            return self._supports_lifecycle_cached

    def get_missing_experience_columns(self) -> tuple[str, ...]:
        if self._missing_experience_cached is not None:
            return self._missing_experience_cached
        with self._conn.cursor() as cur:
            cur.execute(
                "SELECT column_name "
                "FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = 'job_postings' "
                "  AND column_name = ANY(%s)",
                (list(EXPECTED_EXPERIENCE_COLUMNS),),
            )
            present = {row[0] for row in cur.fetchall()}
            self._missing_experience_cached = tuple(
                col for col in EXPECTED_EXPERIENCE_COLUMNS if col not in present
            )
            return self._missing_experience_cached

    def supports_experience_columns(self) -> bool:
        return len(self.get_missing_experience_columns()) == 0

    def fetch_existing_job_states(self) -> dict[tuple[str, str], ExistingJobState]:
        has_url = self.supports_job_url_column()
        has_lc = self.supports_lifecycle_columns()
        has_exp = self.supports_experience_columns()
        url_expr = "job_url" if has_url else "NULL::text"
        lc_expr = (
            "consecutive_missing_runs, expired_at"
            if has_lc
            else "0 AS consecutive_missing_runs, NULL::timestamptz AS expired_at"
        )
        exp_expr = (
            "experience_level, experience_classification_status, "
            "experience_required_years_min, experience_required_years_max, "
            "experience_classification_reason, experience_evidence, "
            "experience_classifier_version"
            if has_exp
            else "NULL::varchar, NULL::varchar, NULL::smallint, NULL::smallint, NULL::text, NULL::text, NULL::varchar"
        )
        with self._conn.cursor() as cur:
            cur.execute(
                f"SELECT job_id, source_name, source_job_id, last_seen_at, is_active, dedup_hash, "
                f"title, description, company_id, location_id, technology_role, employment_type, "
                f"work_mode, posted_date, salary_min, salary_max, salary_currency, salary_period, "
                f"{url_expr}, first_seen_at, {lc_expr}, {exp_expr} "
                f"FROM job_postings"
            )
            return {
                (r[1], r[2]): ExistingJobState(
                    job_id=r[0],
                    source_name=r[1],
                    source_job_id=r[2],
                    last_seen_at=r[3],
                    is_active=bool(r[4]),
                    dedup_hash=r[5],
                    title=r[6],
                    description=r[7],
                    company_id=r[8],
                    location_id=r[9],
                    technology_role=r[10],
                    employment_type=r[11],
                    work_mode=r[12],
                    posted_date=r[13],
                    salary_min=r[14],
                    salary_max=r[15],
                    salary_currency=r[16],
                    salary_period=r[17],
                    job_url=r[18],
                    first_seen_at=r[19],
                    consecutive_missing_runs=int(r[20] or 0),
                    expired_at=r[21],
                    experience_level=r[22],
                    experience_classification_status=r[23],
                    experience_required_years_min=r[24],
                    experience_required_years_max=r[25],
                    experience_classification_reason=r[26],
                    experience_evidence=r[27],
                    experience_classifier_version=r[28],
                )
                for r in cur.fetchall()
            }

    def update_existing_jobs_batch(
        self, updates: list[dict[str, Any]], *, batch_size: int = 250
    ) -> None:
        if not updates:
            return
        has_url = self.supports_job_url_column()
        has_lc = self.supports_lifecycle_columns()
        has_exp = self.supports_experience_columns()
        chunk_size = max(1, batch_size)
        with self._conn.cursor() as cur:
            for start in range(0, len(updates), chunk_size):
                chunk = updates[start : start + chunk_size]
                for u in chunk:
                    set_clauses = [
                        "title = %s",
                        "description = %s",
                        "company_id = %s",
                        "location_id = %s",
                        "technology_role = %s",
                        "employment_type = %s",
                        "work_mode = %s",
                        "posted_date = %s",
                        "salary_min = %s",
                        "salary_max = %s",
                        "salary_currency = %s",
                        "salary_period = %s",
                        "dedup_hash = %s",
                        "last_seen_at = GREATEST(last_seen_at, %s)",
                        "is_active = CASE WHEN %s THEN TRUE ELSE is_active END",
                    ]
                    params: list[Any] = [
                        u["title"][:300],
                        u["description"],
                        u["company_id"],
                        u["location_id"],
                        u["technology_role"][:100],
                        u["employment_type"][:50],
                        u["work_mode"],
                        u["posted_date"],
                        u["salary_min"],
                        u["salary_max"],
                        u["salary_currency"],
                        u["salary_period"],
                        u["dedup_hash"],
                        u["last_seen_at"],
                        bool(u.get("reactivate", False)),
                    ]
                    if has_url:
                        set_clauses.append("job_url = %s")
                        params.append(u.get("job_url"))
                    if has_exp and "experience_level" in u:
                        set_clauses.extend(
                            [
                                "experience_level = %s",
                                "experience_classification_status = %s",
                                "experience_required_years_min = %s",
                                "experience_required_years_max = %s",
                                "experience_classification_reason = %s",
                                "experience_evidence = %s",
                                "experience_classifier_version = %s",
                            ]
                        )
                        params.extend(
                            [
                                u["experience_level"],
                                u["experience_classification_status"],
                                u.get("experience_required_years_min"),
                                u.get("experience_required_years_max"),
                                u.get("experience_classification_reason"),
                                u.get("experience_evidence"),
                                u.get("experience_classifier_version"),
                            ]
                        )
                    if has_lc:
                        set_clauses.extend(
                            [
                                "consecutive_missing_runs = 0",
                                "expired_at = CASE WHEN %s THEN NULL ELSE expired_at END",
                                "last_lifecycle_event = CASE WHEN %s THEN 'reactivated' ELSE 'updated' END",
                                "last_lifecycle_at = %s",
                            ]
                        )
                        params.extend(
                            [
                                bool(u.get("reactivate", False)),
                                bool(u.get("reactivate", False)),
                                u["last_seen_at"],
                            ]
                        )
                    params.append(u["job_id"])
                    cur.execute(
                        f"UPDATE job_postings SET {', '.join(set_clauses)} WHERE job_id = %s",
                        tuple(params),
                    )

    def refresh_job_observations_batch(
        self, updates: list[tuple[int, datetime, bool]], *, batch_size: int = 500
    ) -> None:
        if not updates:
            return
        has_lc = self.supports_lifecycle_columns()
        chunk_size = max(1, batch_size)
        with self._conn.cursor() as cur:
            for start in range(0, len(updates), chunk_size):
                chunk = updates[start : start + chunk_size]
                if has_lc:
                    cur.executemany(
                        "UPDATE job_postings "
                        "SET last_seen_at = GREATEST(last_seen_at, %s), "
                        "    is_active = CASE WHEN %s THEN TRUE ELSE is_active END, "
                        "    consecutive_missing_runs = 0, "
                        "    expired_at = CASE WHEN %s THEN NULL ELSE expired_at END, "
                        "    last_lifecycle_event = CASE WHEN %s THEN 'reactivated' ELSE 'refreshed' END, "
                        "    last_lifecycle_at = %s "
                        "WHERE job_id = %s",
                        [
                            (seen_at, reactivate, reactivate, reactivate, seen_at, job_id)
                            for job_id, seen_at, reactivate in chunk
                        ],
                    )
                else:
                    cur.executemany(
                        "UPDATE job_postings "
                        "SET last_seen_at = GREATEST(last_seen_at, %s), "
                        "    is_active = CASE WHEN %s THEN TRUE ELSE is_active END "
                        "WHERE job_id = %s",
                        [(seen_at, reactivate, job_id) for job_id, seen_at, reactivate in chunk],
                    )

    def increment_missing_runs_batch(
        self, updates: list[tuple[int, int, datetime]], *, batch_size: int = 500
    ) -> None:
        if not updates or not self.supports_lifecycle_columns():
            return
        chunk_size = max(1, batch_size)
        with self._conn.cursor() as cur:
            for start in range(0, len(updates), chunk_size):
                chunk = updates[start : start + chunk_size]
                cur.executemany(
                    "UPDATE job_postings "
                    "SET consecutive_missing_runs = %s, "
                    "    last_lifecycle_event = 'missing_complete_run', "
                    "    last_lifecycle_at = %s "
                    "WHERE job_id = %s AND is_active = TRUE",
                    [(missing_cnt, checked_at, job_id) for job_id, missing_cnt, checked_at in chunk],
                )

    def expire_jobs_batch(
        self,
        job_ids: list[int],
        *,
        expired_at: datetime | None = None,
        batch_size: int = 1000,
    ) -> int:
        if not job_ids:
            return 0
        has_lc = self.supports_lifecycle_columns()
        chunk_size = max(1, batch_size)
        total_updated = 0
        with self._conn.cursor() as cur:
            for start in range(0, len(job_ids), chunk_size):
                chunk = job_ids[start : start + chunk_size]
                if has_lc:
                    cur.execute(
                        "UPDATE job_postings "
                        "SET is_active = FALSE, "
                        "    expired_at = COALESCE(expired_at, %s), "
                        "    last_lifecycle_event = 'expired', "
                        "    last_lifecycle_at = %s "
                        "WHERE job_id = ANY(%s) AND is_active = TRUE",
                        (expired_at or datetime.now(timezone.utc), expired_at or datetime.now(timezone.utc), chunk),
                    )
                else:
                    cur.execute(
                        "UPDATE job_postings SET is_active = FALSE "
                        "WHERE job_id = ANY(%s) AND is_active = TRUE",
                        (chunk,),
                    )
                total_updated += cur.rowcount or 0
        return total_updated
