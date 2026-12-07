"""Factory for building configured, enabled job source connectors."""

from __future__ import annotations

from app.connectors.arbeitnow import ArbeitnowConnector
from app.connectors.ashby import AshbyConnector
from app.connectors.base import SourceConnector
from app.connectors.config import ETLSourceSettings
from app.connectors.greenhouse import GreenhouseConnector
from app.connectors.lever import LeverConnector
from app.connectors.remotive import RemotiveConnector


def build_enabled_connectors(settings: ETLSourceSettings | None = None) -> list[SourceConnector]:
    """Instantiate enabled source connectors from ETLSourceSettings."""
    cfg = settings or ETLSourceSettings()
    connectors: list[SourceConnector] = []
    if cfg.remotive.enabled:
        connectors.append(RemotiveConnector(config=cfg.remotive))
    if cfg.arbeitnow.enabled:
        connectors.append(ArbeitnowConnector(config=cfg.arbeitnow))
    if cfg.greenhouse.enabled and cfg.greenhouse.board_tokens:
        connectors.append(GreenhouseConnector(config=cfg.greenhouse))
    if cfg.lever.enabled and (cfg.lever.company_slugs or cfg.lever.eu_company_slugs):
        connectors.append(LeverConnector(config=cfg.lever))
    if cfg.ashby.enabled and cfg.ashby.board_names:
        connectors.append(AshbyConnector(config=cfg.ashby))
    return connectors
