"""Strictly read-only PostgreSQL preflight check for Phase 18.5 / 19.1 Neon readiness."""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Any

from app.analytics_loader.snapshot import validate_database_url
from app.core.logging import get_etl_logger

REQUIRED_TABLES: tuple[str, ...] = (
    "etl_runs",
    "stg_job_postings",
    "etl_source_logs",
    "etl_rejected_records",
    "companies",
    "locations",
    "skills",
    "job_postings",
    "job_skills",
    "dim_date",
    "dim_country",
    "dim_skill",
    "dim_role",
    "dim_employment_type",
    "fact_job_postings",
    "bridge_job_skill",
)


def load_dotenv_into_env(dotenv_path: Path | None = None) -> None:
    """Load key=value pairs from .env without overwriting existing env vars or printing secrets."""
    path = dotenv_path or (Path(__file__).resolve().parents[3] / ".env")
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, val)


@dataclass
class PreflightReport:
    database_name: str
    schema_name: str
    current_user: str
    postgres_version: str
    transaction_read_only: str = "off"
    missing_tables: list[str] = field(default_factory=list)
    has_job_url_column: bool = False
    table_counts: dict[str, int] = field(default_factory=dict)
    snapshot_dates: list[str] = field(default_factory=list)
    source_counts: dict[str, int] = field(default_factory=dict)
    duplicate_dedup_hashes: int = 0
    read_only_transaction_ok: bool = False
    columns_by_table: dict[str, list[tuple[str, str, str]]] = field(default_factory=dict)
    constraints_by_table: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    indexes_by_table: dict[str, list[str]] = field(default_factory=dict)
    core_baseline: dict[str, Any] = field(default_factory=dict)
    staging_baseline: dict[str, Any] = field(default_factory=dict)
    analytics_baseline: dict[str, Any] = field(default_factory=dict)
    lifecycle_baseline: dict[str, Any] = field(default_factory=dict)


def collect_read_only_preflight(conn: Any, *, detailed: bool = True) -> PreflightReport:
    """Execute strictly read-only SELECT queries inside a READ ONLY transaction."""
    with conn.cursor() as cur:
        cur.execute("BEGIN READ ONLY")
        try:
            cur.execute("SHOW transaction_read_only")
            ro_row = cur.fetchone()
            tx_ro = str(ro_row[0]).lower() if ro_row else "off"
            if tx_ro != "on":
                raise RuntimeError("PostgreSQL READ ONLY transaction could not be verified")

            cur.execute("SELECT current_database(), current_schema(), current_user, version()")
            db_name, schema_name, cur_user, pg_ver = cur.fetchone()

            cur.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = current_schema()"
            )
            existing_tables = {r[0] for r in cur.fetchall()}
            missing = [t for t in REQUIRED_TABLES if t not in existing_tables]

            cur.execute(
                "SELECT EXISTS ("
                "  SELECT 1 FROM information_schema.columns "
                "  WHERE table_schema = current_schema() "
                "    AND table_name = 'job_postings' AND column_name = 'job_url'"
                ")"
            )
            has_job_url = bool(cur.fetchone()[0])

            counts: dict[str, int] = {}
            for tbl in REQUIRED_TABLES:
                if tbl in existing_tables:
                    cur.execute(f"SELECT COUNT(*) FROM {tbl}")
                    counts[tbl] = int(cur.fetchone()[0])

            snap_dates: list[str] = []
            if "fact_job_postings" in existing_tables:
                cur.execute(
                    "SELECT DISTINCT date_key FROM fact_job_postings ORDER BY date_key"
                )
                snap_dates = [r[0].isoformat() for r in cur.fetchall()]

            src_counts: dict[str, int] = {}
            dup_hashes = 0
            if "job_postings" in existing_tables:
                cur.execute(
                    "SELECT source_name, COUNT(*) FROM job_postings GROUP BY source_name ORDER BY source_name"
                )
                src_counts = {r[0]: int(r[1]) for r in cur.fetchall()}
                cur.execute(
                    "SELECT COUNT(*) FROM ("
                    "  SELECT dedup_hash FROM job_postings "
                    "  WHERE dedup_hash IS NOT NULL GROUP BY dedup_hash HAVING COUNT(*) > 1"
                    ") t"
                )
                dup_hashes = int(cur.fetchone()[0])

            columns_by_table: dict[str, list[tuple[str, str, str]]] = {}
            constraints_by_table: dict[str, list[tuple[str, str]]] = {}
            indexes_by_table: dict[str, list[str]] = {}
            core_baseline: dict[str, Any] = {}
            staging_baseline: dict[str, Any] = {}
            analytics_baseline: dict[str, Any] = {}
            lifecycle_baseline: dict[str, Any] = {}

            if detailed:
                cur.execute(
                    "SELECT table_name, column_name, data_type, is_nullable "
                    "FROM information_schema.columns "
                    "WHERE table_schema = current_schema() "
                    "ORDER BY table_name, ordinal_position"
                )
                for tname, cname, dtype, nullable in cur.fetchall():
                    if tname in REQUIRED_TABLES:
                        columns_by_table.setdefault(tname, []).append((cname, dtype, nullable))

                cur.execute(
                    "SELECT c.relname, con.conname, con.contype "
                    "FROM pg_constraint con "
                    "JOIN pg_class c ON c.oid = con.conrelid "
                    "JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = current_schema() "
                    "ORDER BY c.relname, con.conname"
                )
                for tname, conname, contype in cur.fetchall():
                    if tname in REQUIRED_TABLES:
                        constraints_by_table.setdefault(tname, []).append((conname, str(contype)))

                cur.execute(
                    "SELECT tablename, indexname FROM pg_indexes "
                    "WHERE schemaname = current_schema() ORDER BY tablename, indexname"
                )
                for tname, idxname in cur.fetchall():
                    if tname in REQUIRED_TABLES:
                        indexes_by_table.setdefault(tname, []).append(idxname)

                if "job_postings" in existing_tables:
                    cur.execute(
                        "SELECT "
                        "  COUNT(*) AS total, "
                        "  COUNT(*) FILTER (WHERE is_active) AS active, "
                        "  COUNT(*) FILTER (WHERE NOT is_active) AS inactive, "
                        "  COUNT(*) FILTER (WHERE location_id IS NULL) AS missing_loc, "
                        "  COUNT(*) FILTER (WHERE description IS NULL OR TRIM(description) = '') AS missing_desc, "
                        "  COUNT(*) FILTER (WHERE salary_min IS NOT NULL OR salary_max IS NOT NULL) AS with_salary "
                        "FROM job_postings"
                    )
                    r = cur.fetchone()
                    core_baseline = {
                        "total": int(r[0]),
                        "active": int(r[1]),
                        "inactive": int(r[2]),
                        "missing_location": int(r[3]),
                        "missing_description": int(r[4]),
                        "with_salary": int(r[5]),
                    }
                    if has_job_url:
                        cur.execute(
                            "SELECT COUNT(*) FILTER (WHERE job_url IS NOT NULL AND TRIM(job_url) <> '') "
                            "FROM job_postings"
                        )
                        core_baseline["with_job_url"] = int(cur.fetchone()[0])

                    cur.execute(
                        "SELECT COUNT(*) FROM job_postings jp "
                        "WHERE NOT EXISTS (SELECT 1 FROM job_skills js WHERE js.job_id = jp.job_id)"
                    )
                    core_baseline["missing_skills"] = int(cur.fetchone()[0])

                    cur.execute(
                        "SELECT COALESCE(l.country_code, 'XX'), COUNT(*) "
                        "FROM job_postings jp LEFT JOIN locations l ON l.location_id = jp.location_id "
                        "GROUP BY 1 ORDER BY 2 DESC"
                    )
                    core_baseline["by_country"] = {row[0]: int(row[1]) for row in cur.fetchall()}

                    cur.execute(
                        "SELECT employment_type, COUNT(*) FROM job_postings GROUP BY 1 ORDER BY 2 DESC"
                    )
                    core_baseline["by_employment_type"] = {row[0]: int(row[1]) for row in cur.fetchall()}

                    cur.execute(
                        "SELECT source_name, COUNT(*) FILTER (WHERE is_active), "
                        "COUNT(*) FILTER (WHERE NOT is_active), "
                        "MIN(first_seen_at), MAX(first_seen_at), MIN(last_seen_at), MAX(last_seen_at) "
                        "FROM job_postings GROUP BY source_name ORDER BY source_name"
                    )
                    lifecycle_baseline = {
                        row[0]: {
                            "active": int(row[1]),
                            "inactive": int(row[2]),
                            "min_first_seen": row[3].isoformat() if row[3] else None,
                            "max_first_seen": row[4].isoformat() if row[4] else None,
                            "min_last_seen": row[5].isoformat() if row[5] else None,
                            "max_last_seen": row[6].isoformat() if row[6] else None,
                        }
                        for row in cur.fetchall()
                    }

                if "companies" in existing_tables:
                    cur.execute(
                        "SELECT COUNT(*), "
                        "(SELECT COUNT(DISTINCT company_id) FROM job_postings) "
                        "FROM companies"
                    )
                    c_tot, c_ref = cur.fetchone()
                    core_baseline["companies_total"] = int(c_tot)
                    core_baseline["companies_referenced"] = int(c_ref)

                if "locations" in existing_tables:
                    cur.execute(
                        "SELECT COUNT(*), "
                        "(SELECT COUNT(DISTINCT location_id) FROM job_postings WHERE location_id IS NOT NULL) "
                        "FROM locations"
                    )
                    l_tot, l_ref = cur.fetchone()
                    core_baseline["locations_total"] = int(l_tot)
                    core_baseline["locations_referenced"] = int(l_ref)

                if "skills" in existing_tables and "job_skills" in existing_tables:
                    cur.execute(
                        "SELECT COUNT(*), "
                        "(SELECT COUNT(DISTINCT skill_id) FROM job_skills) "
                        "FROM skills"
                    )
                    s_tot, s_ref = cur.fetchone()
                    core_baseline["skills_total"] = int(s_tot)
                    core_baseline["skills_referenced"] = int(s_ref)

                if "stg_job_postings" in existing_tables:
                    cur.execute(
                        "SELECT status, COUNT(*) FROM stg_job_postings GROUP BY status ORDER BY status"
                    )
                    by_status = {row[0]: int(row[1]) for row in cur.fetchall()}
                    cur.execute(
                        "SELECT source_name, COUNT(*) FROM stg_job_postings GROUP BY source_name ORDER BY source_name"
                    )
                    by_src = {row[0]: int(row[1]) for row in cur.fetchall()}
                    staging_baseline = {"by_status": by_status, "by_source": by_src}

                if "fact_job_postings" in existing_tables and "bridge_job_skill" in existing_tables:
                    cur.execute(
                        "SELECT COUNT(*), "
                        "(SELECT COUNT(*) FROM bridge_job_skill), "
                        "MAX(date_key) "
                        "FROM fact_job_postings"
                    )
                    f_cnt, b_cnt, latest_d = cur.fetchone()
                    latest_jobs = 0
                    if latest_d is not None:
                        cur.execute(
                            "SELECT COUNT(*) FROM fact_job_postings WHERE date_key = %s",
                            (latest_d,),
                        )
                        latest_jobs = int(cur.fetchone()[0])
                    cur.execute(
                        "SELECT COUNT(*) FROM bridge_job_skill b "
                        "WHERE NOT EXISTS (SELECT 1 FROM fact_job_postings f WHERE f.fact_id = b.fact_id)"
                    )
                    orphan_bridges = int(cur.fetchone()[0])
                    analytics_baseline = {
                        "fact_rows": int(f_cnt),
                        "bridge_rows": int(b_cnt),
                        "latest_snapshot_date": latest_d.isoformat() if latest_d else None,
                        "latest_snapshot_jobs": latest_jobs,
                        "orphan_bridges": orphan_bridges,
                    }

            cur.execute("ROLLBACK")
            return PreflightReport(
                database_name=str(db_name),
                schema_name=str(schema_name),
                current_user=str(cur_user),
                postgres_version=str(pg_ver),
                transaction_read_only=tx_ro,
                missing_tables=missing,
                has_job_url_column=has_job_url,
                table_counts=counts,
                snapshot_dates=snap_dates,
                source_counts=src_counts,
                duplicate_dedup_hashes=dup_hashes,
                read_only_transaction_ok=True,
                columns_by_table=columns_by_table,
                constraints_by_table=constraints_by_table,
                indexes_by_table=indexes_by_table,
                core_baseline=core_baseline,
                staging_baseline=staging_baseline,
                analytics_baseline=analytics_baseline,
                lifecycle_baseline=lifecycle_baseline,
            )
        except Exception:
            cur.execute("ROLLBACK")
            raise


def main() -> int:
    load_dotenv_into_env()
    logger = get_etl_logger("etl.preflight")
    app_env = os.environ.get("APP_ENV", "").strip().lower()
    if app_env != "development":
        logger.error("Preflight blocked: APP_ENV must be 'development' (got %r)", app_env or "unset")
        return 2

    db_url = validate_database_url(os.environ.get("DATABASE_URL"))
    import psycopg

    with psycopg.connect(db_url, connect_timeout=15) as conn:
        report = collect_read_only_preflight(conn)
        logger.info(
            "Read-only preflight ok: db=%s schema=%s ro=%s missing_tables=%d snapshots=%d",
            report.database_name,
            report.schema_name,
            report.transaction_read_only,
            len(report.missing_tables),
            len(report.snapshot_dates),
        )
        return 1 if report.missing_tables else 0


if __name__ == "__main__":
    raise SystemExit(main())
