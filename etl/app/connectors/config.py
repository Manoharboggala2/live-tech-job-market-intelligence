"""External job source connector configurations (separated from business logic)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RemotiveConfig(BaseModel):
    enabled: bool = True
    base_url: str = "https://remotive.com/api/remote-jobs"
    category: str | None = "software-dev"
    categories: list[str] | None = None
    search: str | None = None
    company_name: str | None = None
    limit: int | None = Field(default=100, ge=1, le=500)
    timeout_seconds: float = Field(default=15.0, gt=0)
    max_retries: int = Field(default=2, ge=0, le=5)
    backoff_base_seconds: float = Field(default=1.0, ge=0)
    # Remotive blocks >2 req/min; 35s interval keeps single-call/low-frequency usage safe
    min_request_interval_seconds: float = Field(default=35.0, ge=0)


class ArbeitnowConfig(BaseModel):
    enabled: bool = True
    base_url: str = "https://www.arbeitnow.com/api/job-board-api"
    visa_sponsorship: bool | None = None
    max_pages: int = Field(default=5, ge=1, le=20)
    timeout_seconds: float = Field(default=15.0, gt=0)
    max_retries: int = Field(default=2, ge=0, le=5)
    backoff_base_seconds: float = Field(default=1.0, ge=0)
    min_request_interval_seconds: float = Field(default=2.0, ge=0)


class GreenhouseConfig(BaseModel):
    enabled: bool = True
    base_url: str = "https://boards-api.greenhouse.io/v1/boards"
    board_tokens: list[str] = Field(default_factory=list)
    max_boards_per_run: int = Field(default=30, ge=1, le=200)
    include_content: bool = True
    max_consecutive_failures: int = Field(default=3, ge=1, le=20)
    timeout_seconds: float = Field(default=15.0, gt=0)
    max_retries: int = Field(default=2, ge=0, le=5)
    backoff_base_seconds: float = Field(default=1.0, ge=0)
    min_request_interval_seconds: float = Field(default=1.0, ge=0)


class LeverConfig(BaseModel):
    enabled: bool = True
    base_url: str = "https://api.lever.co/v0/postings"
    eu_base_url: str = "https://api.eu.lever.co/v0/postings"
    company_slugs: list[str] = Field(default_factory=list)
    eu_company_slugs: list[str] = Field(default_factory=list)
    max_companies_per_run: int = Field(default=30, ge=1, le=200)
    page_size: int = Field(default=100, ge=1, le=100)
    max_pages_per_company: int = Field(default=5, ge=1, le=50)
    max_consecutive_failures: int = Field(default=3, ge=1, le=20)
    timeout_seconds: float = Field(default=15.0, gt=0)
    max_retries: int = Field(default=2, ge=0, le=5)
    backoff_base_seconds: float = Field(default=1.0, ge=0)
    min_request_interval_seconds: float = Field(default=1.0, ge=0)


class AshbyConfig(BaseModel):
    enabled: bool = True
    base_url: str = "https://api.ashbyhq.com/posting-api/job-board"
    board_names: list[str] = Field(default_factory=list)
    max_boards_per_run: int = Field(default=25, ge=1, le=200)
    max_pages_per_board: int = Field(default=20, ge=1, le=50)
    include_compensation: bool = True
    include_unlisted: bool = False
    max_consecutive_failures: int = Field(default=3, ge=1, le=20)
    timeout_seconds: float = Field(default=15.0, gt=0)
    max_retries: int = Field(default=2, ge=0, le=5)
    backoff_base_seconds: float = Field(default=1.0, ge=0)
    min_request_interval_seconds: float = Field(default=1.0, ge=0)


# Verified public Greenhouse board tokens (diverse Indian, remote-first, product, SaaS, AI/data, mid-size)
CURATED_GREENHOUSE_BOARD_TOKENS: tuple[str, ...] = (
    "groww",
    "databricks",
    "toast",
    "gitlab",
    "canonical",
    "vercel",
    "figma",
    "anthropic",
    "scaleai",
    "datadog",
    "cloudflare",
    "stripe",
    "mongodb",
    "rubrik",
    "cockroachlabs",
    "airtable",
    "calendly",
    "discord",
    "reddit",
    "coinbase",
    "focalsystems",
    "nearform",
    "mitratech",
    "legion",
)

# Verified public Lever company slugs (diverse Indian, EU/remote, fintech, SaaS, AI/robotics)
CURATED_LEVER_COMPANY_SLUGS: tuple[str, ...] = (
    "meesho",
    "cred",
    "zeta",
    "paytm",
    "netomi",
    "airtm",
    "resilinc",
    "wypoon",
    "spotify",
    "palantir",
    "zoox",
    "angellist",
    "outreach",
)


# Verified public Ashby job board tokens (verified HTTP 200 with compensation metadata)
CURATED_ASHBY_BOARD_NAMES: tuple[str, ...] = (
    "linear",
    "ramp",
    "notion",
    "perplexity",
    "supabase",
    "posthog",
)

# Multi-category Remotive defaults obeying 35s request spacing
PHASE1_REMOTIVE_CATEGORIES: tuple[str, ...] = (
    "software-dev",
    "data",
    "devops",
    "qa",
)


class ETLSourceSettings(BaseModel):
    """Top-level configuration for enabled job sources and batch limits."""

    batch_size: int = Field(default=100, ge=1, le=1000)
    user_agent: str = "live-tech-job-market-intelligence-etl/0.1"
    remotive: RemotiveConfig = Field(default_factory=RemotiveConfig)
    arbeitnow: ArbeitnowConfig = Field(default_factory=ArbeitnowConfig)
    greenhouse: GreenhouseConfig = Field(default_factory=GreenhouseConfig)
    lever: LeverConfig = Field(default_factory=LeverConfig)
    ashby: AshbyConfig = Field(default_factory=AshbyConfig)


def build_curated_source_settings(
    *,
    include_remotive: bool = True,
    include_arbeitnow: bool = True,
    include_greenhouse: bool = True,
    include_lever: bool = True,
    include_ashby: bool = False,
    max_greenhouse_boards: int = 30,
    max_lever_companies: int = 30,
    max_ashby_boards: int = 25,
    remotive_categories: list[str] | None = None,
    arbeitnow_max_pages: int = 5,
) -> ETLSourceSettings:
    """Build ETLSourceSettings populated with verified curated Greenhouse, Lever & optional Ashby allowlists."""
    return ETLSourceSettings(
        remotive=RemotiveConfig(
            enabled=include_remotive,
            categories=list(remotive_categories) if remotive_categories is not None else None,
        ),
        arbeitnow=ArbeitnowConfig(
            enabled=include_arbeitnow,
            max_pages=arbeitnow_max_pages,
        ),
        greenhouse=GreenhouseConfig(
            enabled=include_greenhouse,
            board_tokens=list(CURATED_GREENHOUSE_BOARD_TOKENS),
            max_boards_per_run=max_greenhouse_boards,
        ),
        lever=LeverConfig(
            enabled=include_lever,
            company_slugs=list(CURATED_LEVER_COMPANY_SLUGS),
            max_companies_per_run=max_lever_companies,
            page_size=100,
        ),
        ashby=AshbyConfig(
            enabled=include_ashby,
            board_names=list(CURATED_ASHBY_BOARD_NAMES),
            max_boards_per_run=max_ashby_boards,
        ),
    )


def build_phase1_expansion_settings() -> ETLSourceSettings:
    """Build full Phase 1 five-source ETL settings (Remotive multi-category, Arbeitnow, Greenhouse 24, Lever, Ashby)."""
    return build_curated_source_settings(
        include_remotive=True,
        include_arbeitnow=True,
        include_greenhouse=True,
        include_lever=True,
        include_ashby=True,
        max_greenhouse_boards=30,
        max_lever_companies=30,
        max_ashby_boards=25,
        remotive_categories=list(PHASE1_REMOTIVE_CATEGORIES),
        arbeitnow_max_pages=5,
    )
