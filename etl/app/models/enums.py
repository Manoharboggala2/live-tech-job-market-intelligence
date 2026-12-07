"""ETL enumerations aligned with PostgreSQL CHECK constraints."""

from enum import Enum


class WorkMode(str, Enum):
    REMOTE = "remote"
    HYBRID = "hybrid"
    ON_SITE = "on_site"
    UNKNOWN = "unknown"


class EmploymentType(str, Enum):
    FULL_TIME = "Full-time"
    CONTRACT = "Contract"
    PART_TIME = "Part-time"
    INTERNSHIP = "Internship"
    FREELANCE = "Freelance"
    UNKNOWN = "Unknown"


class SalaryPeriod(str, Enum):
    HOURLY = "hourly"
    MONTHLY = "monthly"
    ANNUAL = "annual"
    UNKNOWN = "unknown"


class StagingStatus(str, Enum):
    RAW = "raw"
    VALIDATED = "validated"
    REJECTED = "rejected"


class ETLRunStatus(str, Enum):
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL_SUCCESS = "partial_success"
    FAILED = "failed"


class SourceLogStatus(str, Enum):
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"


class RunCompleteness(str, Enum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    FAILED = "failed"
    RATE_LIMITED = "rate_limited"
    TRUNCATED = "truncated"
    EMPTY = "empty"
    CAPPED = "capped"
    UNKNOWN = "unknown"
