"""Reusable polite HTTP client with conservative rate limiting and transient retries."""

from __future__ import annotations

import random
import time
from typing import Any, Callable

import httpx

from app.core.logging import get_etl_logger

_TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}
_MAX_RETRY_AFTER_SECONDS = 120.0


def _parse_retry_after(header_value: str | None) -> float | None:
    """Parse numeric Retry-After header seconds, bounded to a safe ceiling."""
    if not header_value:
        return None
    try:
        seconds = float(header_value.strip())
    except ValueError:
        return None
    if seconds < 0:
        return 0.0
    return min(seconds, _MAX_RETRY_AFTER_SECONDS)


class ConnectorHttpError(RuntimeError):
    """Raised when an HTTP source request fails permanently or exhausts retries."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class PoliteHttpClient:
    """Reusable synchronous HTTP client with rate limiting, retries, and clean resource closing."""

    def __init__(
        self,
        timeout_seconds: float = 15.0,
        max_retries: int = 2,
        backoff_base_seconds: float = 1.0,
        min_request_interval_seconds: float = 1.0,
        user_agent: str = "live-tech-job-market-intelligence-etl/0.1",
        client: httpx.Client | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        monotonic_fn: Callable[[], float] = time.monotonic,
        jitter_ratio: float = 0.0,
        rand_fn: Callable[[], float] = random.random,
        max_backoff_seconds: float = 30.0,
    ) -> None:
        self._max_retries = max_retries
        self._backoff_base = backoff_base_seconds
        self._min_interval = min_request_interval_seconds
        self._sleep = sleep_fn
        self._monotonic = monotonic_fn
        self._jitter_ratio = max(0.0, min(0.5, jitter_ratio))
        self._rand = rand_fn
        self._max_backoff = max(0.0, max_backoff_seconds)
        self.retry_count: int = 0
        self._last_request_at: float | None = None
        self._owns_client = client is None
        self._client = client or httpx.Client(
            timeout=timeout_seconds,
            headers={"User-Agent": user_agent, "Accept": "application/json"},
            follow_redirects=True,
        )
        self._logger = get_etl_logger("etl.http")

    def _apply_jitter(self, delay: float) -> float:
        if delay <= 0 or self._jitter_ratio <= 0:
            return delay
        factor = 1.0 + ((self._rand() * 2.0) - 1.0) * self._jitter_ratio
        return max(0.0, round(delay * factor, 3))

    def __enter__(self) -> PoliteHttpClient:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _respect_rate_limit(self) -> None:
        if self._min_interval <= 0 or self._last_request_at is None:
            return
        elapsed = self._monotonic() - self._last_request_at
        remaining = self._min_interval - elapsed
        if remaining > 0:
            self._sleep(remaining)

    def get_json(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Perform a GET request and return parsed JSON object, retrying only transient errors."""
        data = self.get_json_any(url, params=params)
        if not isinstance(data, dict):
            raise ConnectorHttpError("Expected JSON object response from source")
        return data

    def get_json_any(
        self, url: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any] | list[Any]:
        """Perform a GET request and return parsed JSON object or array."""
        last_exc: Exception | None = None

        for attempt in range(self._max_retries + 1):
            self._respect_rate_limit()
            self._last_request_at = self._monotonic()

            try:
                response = self._client.get(url, params=params)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                if attempt < self._max_retries:
                    self.retry_count += 1
                    raw_delay = self._backoff_base * (2**attempt)
                    capped_delay = min(raw_delay, self._max_backoff) if self._max_backoff > 0 else raw_delay
                    delay = self._apply_jitter(capped_delay)
                    self._logger.warning(
                        "Transient transport error (%s); retrying in %.2fs",
                        type(exc).__name__,
                        delay,
                    )
                    if delay > 0:
                        self._sleep(delay)
                    continue
                raise ConnectorHttpError(f"Request failed after retries: {type(exc).__name__}") from exc

            if response.status_code in _TRANSIENT_STATUS_CODES:
                last_exc = ConnectorHttpError(
                    f"Transient HTTP {response.status_code}",
                    status_code=response.status_code,
                )
                if attempt < self._max_retries:
                    self.retry_count += 1
                    raw_delay = self._backoff_base * (2**attempt)
                    capped_delay = min(raw_delay, self._max_backoff) if self._max_backoff > 0 else raw_delay
                    backoff_delay = self._apply_jitter(capped_delay)
                    retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                    delay = max(backoff_delay, retry_after) if retry_after is not None else backoff_delay
                    self._logger.warning(
                        "Transient HTTP %s; retrying in %.2fs",
                        response.status_code,
                        delay,
                    )
                    if delay > 0:
                        self._sleep(delay)
                    continue
                raise last_exc

            if response.status_code >= 400:
                raise ConnectorHttpError(
                    f"Permanent HTTP error {response.status_code}",
                    status_code=response.status_code,
                )

            try:
                data = response.json()
            except ValueError as exc:
                raise ConnectorHttpError("Malformed JSON response from source") from exc

            if not isinstance(data, (dict, list)):
                raise ConnectorHttpError("Expected JSON object or array response from source")
            return data

        raise ConnectorHttpError("Request failed") from last_exc
