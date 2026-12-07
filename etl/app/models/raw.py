"""Raw source ingestion model."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


class RawJobRecord(BaseModel):
    """Preserves original source metadata and unparsed JSON payload."""

    source_name: str = Field(..., min_length=1, max_length=50)
    source_job_id: str = Field(..., min_length=1, max_length=100)
    raw_payload: dict[str, Any]
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
