"""Analytics repository abstractions for read-only dry-run and transactional writes."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from decimal import Decimal
from typing import Any

from app.analytics_loader.models import CoreJobInput, CoreJobSkillInput


class AnalyticsRepository(ABC):
    """Data-access contract for reading core state and writing star-schema tables."""

    @abstractmethod
    def date_exists(self, date_key: date) -> bool:
        """Return True if date_key exists in dim_date."""

    def ensure_date(self, date_key: date) -> None:
        """Ensure date_key exists in dim_date (idempotent)."""
        raise NotImplementedError

    @abstractmethod
    def fetch_core_jobs(self, limit: int | None = None) -> list[CoreJobInput]:
        """Fetch core job_postings joined with locations."""

    @abstractmethod
    def fetch_core_job_skills(self) -> list[CoreJobSkillInput]:
        """Fetch core job_skills rows."""

    @abstractmethod
    def fetch_existing_roles(self) -> dict[str, int]:
        """Return role_name -> role_id."""

    @abstractmethod
    def fetch_existing_employment_types(self) -> dict[str, int]:
        """Return emp_type_name -> emp_type_id."""

    @abstractmethod
    def fetch_existing_countries(self) -> set[str]:
        """Return existing country_code set in dim_country."""

    @abstractmethod
    def fetch_existing_dim_skills(self) -> set[int]:
        """Return existing skill_id set in dim_skill."""

    @abstractmethod
    def fetch_existing_facts_for_date(self, date_key: date) -> dict[int, int]:
        """Return job_id -> fact_id for existing snapshots on date_key."""

    @abstractmethod
    def upsert_role(self, role_name: str) -> int:
        """Insert or reuse role in dim_role and return role_id."""

    @abstractmethod
    def upsert_employment_type(self, emp_type_name: str) -> int:
        """Insert or reuse employment type in dim_employment_type and return emp_type_id."""

    @abstractmethod
    def upsert_country(self, country_code: str, country_name: str) -> None:
        """Insert country_code into dim_country if absent."""

    @abstractmethod
    def upsert_fact_job_posting(self, payload: dict[str, Any]) -> int:
        """Upsert fact_job_postings on (job_id, date_key) and return fact_id."""

    @abstractmethod
    def upsert_bridge_job_skills_batch(
        self, fact_id: int, items: list[tuple[int, Decimal]]
    ) -> None:
        """Upsert (fact_id, skill_id, confidence) rows into bridge_job_skill."""

    def upsert_fact_job_postings_batch(
        self, payloads: list[dict[str, Any]], *, batch_size: int = 250
    ) -> dict[int, int]:
        """Batch-upsert fact_job_postings on (job_id, date_key) and return job_id -> fact_id."""
        result: dict[int, int] = {}
        for payload in payloads:
            result[payload["job_id"]] = self.upsert_fact_job_posting(payload)
        return result

    def upsert_bridge_job_skills_bulk(
        self, rows: list[tuple[int, int, Decimal]], *, batch_size: int = 1000
    ) -> None:
        """Batch-upsert (fact_id, skill_id, confidence) rows into bridge_job_skill."""
        by_fact: dict[int, list[tuple[int, Decimal]]] = {}
        for fact_id, skill_id, conf in rows:
            by_fact.setdefault(fact_id, []).append((skill_id, conf))
        for fact_id, items in by_fact.items():
            self.upsert_bridge_job_skills_batch(fact_id, items)


class InMemoryAnalyticsRepository(AnalyticsRepository):
    """In-memory repository for deterministic offline tests."""

    def __init__(
        self,
        core_jobs: list[CoreJobInput] | None = None,
        core_job_skills: list[CoreJobSkillInput] | None = None,
        valid_dates: set[date] | None = None,
        dim_skills: set[int] | None = None,
    ) -> None:
        self.core_jobs = core_jobs or []
        self.core_job_skills = core_job_skills or []
        self.dim_dates: set[date] = valid_dates if valid_dates is not None else set()
        self.dim_roles: dict[str, int] = {}
        self.dim_employment_types: dict[str, int] = {}
        self.dim_countries: dict[str, str] = {}
        self.dim_skills: set[int] = dim_skills if dim_skills is not None else set()
        self.facts: dict[tuple[int, date], dict[str, Any]] = {}
        self.bridges: dict[tuple[int, int], Decimal] = {}
        self._seq = {"role": 0, "emp": 0, "fact": 0}

    def date_exists(self, date_key: date) -> bool:
        return date_key in self.dim_dates

    def ensure_date(self, date_key: date) -> None:
        self.dim_dates.add(date_key)

    def fetch_core_jobs(self, limit: int | None = None) -> list[CoreJobInput]:
        rows = sorted(self.core_jobs, key=lambda r: r.job_id)
        return rows[:limit] if limit is not None else rows

    def fetch_core_job_skills(self) -> list[CoreJobSkillInput]:
        return list(self.core_job_skills)

    def fetch_existing_roles(self) -> dict[str, int]:
        return dict(self.dim_roles)

    def fetch_existing_employment_types(self) -> dict[str, int]:
        return dict(self.dim_employment_types)

    def fetch_existing_countries(self) -> set[str]:
        return set(self.dim_countries.keys())

    def fetch_existing_dim_skills(self) -> set[int]:
        return set(self.dim_skills)

    def fetch_existing_facts_for_date(self, date_key: date) -> dict[int, int]:
        return {
            jid: v["fact_id"]
            for (jid, d), v in self.facts.items()
            if d == date_key
        }

    def upsert_role(self, role_name: str) -> int:
        if role_name in self.dim_roles:
            return self.dim_roles[role_name]
        self._seq["role"] += 1
        rid = self._seq["role"]
        self.dim_roles[role_name] = rid
        return rid

    def upsert_employment_type(self, emp_type_name: str) -> int:
        if emp_type_name in self.dim_employment_types:
            return self.dim_employment_types[emp_type_name]
        self._seq["emp"] += 1
        eid = self._seq["emp"]
        self.dim_employment_types[emp_type_name] = eid
        return eid

    def upsert_country(self, country_code: str, country_name: str) -> None:
        self.dim_countries.setdefault(country_code, country_name)

    def upsert_fact_job_posting(self, payload: dict[str, Any]) -> int:
        key = (payload["job_id"], payload["date_key"])
        if key in self.facts:
            fid = self.facts[key]["fact_id"]
            self.facts[key] = {**payload, "fact_id": fid}
            return fid
        self._seq["fact"] += 1
        fid = self._seq["fact"]
        self.facts[key] = {**payload, "fact_id": fid}
        return fid

    def upsert_bridge_job_skills_batch(
        self, fact_id: int, items: list[tuple[int, Decimal]]
    ) -> None:
        for skill_id, conf in items:
            self.bridges[(fact_id, skill_id)] = conf

    def upsert_fact_job_postings_batch(
        self, payloads: list[dict[str, Any]], *, batch_size: int = 250
    ) -> dict[int, int]:
        result: dict[int, int] = {}
        chunk_size = max(1, batch_size)
        for i in range(0, len(payloads), chunk_size):
            for payload in payloads[i : i + chunk_size]:
                result[payload["job_id"]] = self.upsert_fact_job_posting(payload)
        return result

    def upsert_bridge_job_skills_bulk(
        self, rows: list[tuple[int, int, Decimal]], *, batch_size: int = 1000
    ) -> None:
        chunk_size = max(1, batch_size)
        for i in range(0, len(rows), chunk_size):
            for fact_id, skill_id, conf in rows[i : i + chunk_size]:
                self.bridges[(fact_id, skill_id)] = conf


class PsycopgAnalyticsRepository(AnalyticsRepository):
    """PostgreSQL AnalyticsRepository using psycopg3."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def date_exists(self, date_key: date) -> bool:
        with self._conn.cursor() as cur:
            cur.execute("SELECT EXISTS (SELECT 1 FROM dim_date WHERE date_key = %s)", (date_key,))
            return bool(cur.fetchone()[0])

    def ensure_date(self, date_key: date) -> None:
        quarter_num = (date_key.month - 1) // 3 + 1
        week_of_year = date_key.isocalendar().week
        month_name = date_key.strftime("%B")
        day_name = date_key.strftime("%A")
        is_weekend = date_key.weekday() >= 5
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO dim_date ("
                "date_key, year_num, month_num, day_num, week_of_year, "
                "quarter_num, month_name, day_name, is_weekend"
                ") VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (date_key) DO NOTHING",
                (
                    date_key,
                    date_key.year,
                    date_key.month,
                    date_key.day,
                    week_of_year,
                    quarter_num,
                    month_name,
                    day_name,
                    is_weekend,
                ),
            )

    def fetch_core_jobs(self, limit: int | None = None) -> list[CoreJobInput]:
        sql = """
            SELECT
                jp.job_id,
                jp.technology_role,
                jp.employment_type,
                jp.work_mode,
                COALESCE(TRIM(l.country_code), 'XX') AS country_code,
                COALESCE(l.country_name, 'Unknown / Global') AS country_name,
                jp.salary_min,
                jp.salary_max,
                TRIM(jp.salary_currency) AS salary_currency,
                jp.salary_period,
                jp.posted_date,
                jp.is_active
            FROM job_postings jp
            LEFT JOIN locations l ON l.location_id = jp.location_id
            ORDER BY jp.job_id
        """
        params: tuple[Any, ...] = ()
        if limit is not None:
            sql += " LIMIT %s"
            params = (limit,)
        with self._conn.cursor() as cur:
            cur.execute(sql, params)
            return [
                CoreJobInput(
                    job_id=r[0],
                    technology_role=r[1],
                    employment_type=r[2],
                    work_mode=r[3],
                    country_code=r[4],
                    country_name=r[5],
                    salary_min=r[6],
                    salary_max=r[7],
                    salary_currency=r[8],
                    salary_period=r[9],
                    posted_date=r[10],
                    is_active=r[11],
                )
                for r in cur.fetchall()
            ]

    def fetch_core_job_skills(self) -> list[CoreJobSkillInput]:
        with self._conn.cursor() as cur:
            cur.execute("SELECT job_id, skill_id, confidence FROM job_skills ORDER BY job_id, skill_id")
            return [CoreJobSkillInput(r[0], r[1], r[2]) for r in cur.fetchall()]

    def fetch_existing_roles(self) -> dict[str, int]:
        with self._conn.cursor() as cur:
            cur.execute("SELECT role_name, role_id FROM dim_role")
            return {r[0]: r[1] for r in cur.fetchall()}

    def fetch_existing_employment_types(self) -> dict[str, int]:
        with self._conn.cursor() as cur:
            cur.execute("SELECT emp_type_name, emp_type_id FROM dim_employment_type")
            return {r[0]: r[1] for r in cur.fetchall()}

    def fetch_existing_countries(self) -> set[str]:
        with self._conn.cursor() as cur:
            cur.execute("SELECT TRIM(country_code) FROM dim_country")
            return {r[0] for r in cur.fetchall()}

    def fetch_existing_dim_skills(self) -> set[int]:
        with self._conn.cursor() as cur:
            cur.execute("SELECT skill_id FROM dim_skill")
            return {r[0] for r in cur.fetchall()}

    def fetch_existing_facts_for_date(self, date_key: date) -> dict[int, int]:
        with self._conn.cursor() as cur:
            cur.execute(
                "SELECT job_id, fact_id FROM fact_job_postings WHERE date_key = %s",
                (date_key,),
            )
            return {r[0]: r[1] for r in cur.fetchall()}

    def upsert_role(self, role_name: str) -> int:
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO dim_role (role_name) VALUES (%s) "
                "ON CONFLICT (role_name) DO UPDATE SET role_name = dim_role.role_name "
                "RETURNING role_id",
                (role_name[:100],),
            )
            return cur.fetchone()[0]

    def upsert_employment_type(self, emp_type_name: str) -> int:
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO dim_employment_type (emp_type_name) VALUES (%s) "
                "ON CONFLICT (emp_type_name) DO UPDATE SET emp_type_name = dim_employment_type.emp_type_name "
                "RETURNING emp_type_id",
                (emp_type_name[:50],),
            )
            return cur.fetchone()[0]

    def upsert_country(self, country_code: str, country_name: str) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO dim_country (country_code, country_name) VALUES (%s, %s) "
                "ON CONFLICT (country_code) DO NOTHING",
                (country_code[:2], country_name[:100]),
            )

    def upsert_fact_job_posting(self, payload: dict[str, Any]) -> int:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO fact_job_postings (
                    job_id, date_key, country_code, role_id, employment_type_id,
                    work_mode, salary_min, salary_max, salary_currency,
                    salary_period, posted_date, is_active
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (job_id, date_key) DO UPDATE SET
                    country_code       = EXCLUDED.country_code,
                    role_id            = EXCLUDED.role_id,
                    employment_type_id = EXCLUDED.employment_type_id,
                    work_mode          = EXCLUDED.work_mode,
                    salary_min         = EXCLUDED.salary_min,
                    salary_max         = EXCLUDED.salary_max,
                    salary_currency    = EXCLUDED.salary_currency,
                    salary_period      = EXCLUDED.salary_period,
                    posted_date        = EXCLUDED.posted_date,
                    is_active          = EXCLUDED.is_active
                RETURNING fact_id
                """,
                (
                    payload["job_id"],
                    payload["date_key"],
                    payload["country_code"],
                    payload["role_id"],
                    payload["employment_type_id"],
                    payload["work_mode"],
                    payload["salary_min"],
                    payload["salary_max"],
                    payload["salary_currency"],
                    payload["salary_period"],
                    payload["posted_date"],
                    payload["is_active"],
                ),
            )
            return cur.fetchone()[0]

    def upsert_bridge_job_skills_batch(
        self, fact_id: int, items: list[tuple[int, Decimal]]
    ) -> None:
        if not items:
            return
        self.upsert_bridge_job_skills_bulk([(fact_id, sid, conf) for sid, conf in items])

    def upsert_fact_job_postings_batch(
        self, payloads: list[dict[str, Any]], *, batch_size: int = 250
    ) -> dict[int, int]:
        if not payloads:
            return {}
        chunk_size = max(1, batch_size)
        result: dict[int, int] = {}
        row_ph = "(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
        for start in range(0, len(payloads), chunk_size):
            chunk = payloads[start : start + chunk_size]
            values_sql = ", ".join([row_ph] * len(chunk))
            params: list[Any] = []
            for p in chunk:
                params.extend(
                    [
                        p["job_id"],
                        p["date_key"],
                        p["country_code"],
                        p["role_id"],
                        p["employment_type_id"],
                        p["work_mode"],
                        p["salary_min"],
                        p["salary_max"],
                        p["salary_currency"],
                        p["salary_period"],
                        p["posted_date"],
                        p["is_active"],
                    ]
                )
            sql = (
                "INSERT INTO fact_job_postings ("
                "job_id, date_key, country_code, role_id, employment_type_id, "
                "work_mode, salary_min, salary_max, salary_currency, "
                "salary_period, posted_date, is_active"
                f") VALUES {values_sql} "
                "ON CONFLICT (job_id, date_key) DO UPDATE SET "
                "country_code = EXCLUDED.country_code, "
                "role_id = EXCLUDED.role_id, "
                "employment_type_id = EXCLUDED.employment_type_id, "
                "work_mode = EXCLUDED.work_mode, "
                "salary_min = EXCLUDED.salary_min, "
                "salary_max = EXCLUDED.salary_max, "
                "salary_currency = EXCLUDED.salary_currency, "
                "salary_period = EXCLUDED.salary_period, "
                "posted_date = EXCLUDED.posted_date, "
                "is_active = EXCLUDED.is_active "
                "RETURNING job_id, fact_id"
            )
            with self._conn.cursor() as cur:
                cur.execute(sql, tuple(params))
                for jid, fid in cur.fetchall():
                    result[jid] = fid
        return result

    def upsert_bridge_job_skills_bulk(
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
                    f"INSERT INTO bridge_job_skill (fact_id, skill_id, confidence) VALUES {values_sql} "
                    "ON CONFLICT (fact_id, skill_id) DO UPDATE SET confidence = EXCLUDED.confidence",
                    tuple(params),
                )
