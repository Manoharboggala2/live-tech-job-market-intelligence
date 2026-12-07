"""ETL data models."""

from app.models.canonical import CanonicalJobRecord
from app.models.enums import (
    EmploymentType,
    ETLRunStatus,
    SalaryPeriod,
    SourceLogStatus,
    StagingStatus,
    WorkMode,
)
from app.models.raw import RawJobRecord
from app.models.staging import (
    ETLRunRecord,
    ETLSourceLogRecord,
    RejectedJobRecord,
    StagingJobRecord,
)

__all__ = [
    "CanonicalJobRecord",
    "EmploymentType",
    "ETLRunRecord",
    "ETLRunStatus",
    "ETLSourceLogRecord",
    "RawJobRecord",
    "RejectedJobRecord",
    "SalaryPeriod",
    "SourceLogStatus",
    "StagingJobRecord",
    "StagingStatus",
    "WorkMode",
]
