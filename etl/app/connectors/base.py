"""Source connector interfaces for job data ingestion."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterable

from app.models.enums import RunCompleteness
from app.models.raw import RawJobRecord


class SourceConnector(ABC):
    """Abstract base class for external job source connectors."""

    source_name: str
    last_fetch_completeness: RunCompleteness | None = None

    @abstractmethod
    def fetch_raw_jobs(self) -> Iterable[RawJobRecord]:
        """Yield RawJobRecord items from the configured source."""


class InMemorySourceConnector(SourceConnector):
    """In-memory synthetic source connector for local testing and dry runs."""

    def __init__(self, source_name: str, records: list[RawJobRecord]) -> None:
        self.source_name = source_name
        self._records = records

    def fetch_raw_jobs(self) -> Iterable[RawJobRecord]:
        return list(self._records)
