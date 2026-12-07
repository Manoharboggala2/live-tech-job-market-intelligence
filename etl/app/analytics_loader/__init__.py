"""Analytics star-schema loader package."""

from app.analytics_loader.loader import AnalyticsLoader
from app.analytics_loader.models import AnalyticsLoadReport, CoreJobInput, CoreJobSkillInput
from app.analytics_loader.repository import (
    AnalyticsRepository,
    InMemoryAnalyticsRepository,
    PsycopgAnalyticsRepository,
)

__all__ = [
    "AnalyticsLoadReport",
    "AnalyticsLoader",
    "AnalyticsRepository",
    "CoreJobInput",
    "CoreJobSkillInput",
    "InMemoryAnalyticsRepository",
    "PsycopgAnalyticsRepository",
]
