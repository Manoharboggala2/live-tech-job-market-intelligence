"""Tests for Windows-compatible asyncio event-loop configuration."""

from __future__ import annotations

import asyncio
import sys
from unittest.mock import patch

from app.core.event_loop import configure_windows_event_loop_policy, create_event_loop


def test_configure_windows_event_loop_policy_sets_selector_on_win32() -> None:
    if sys.platform != "win32":
        return

    original_policy = asyncio.get_event_loop_policy()
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        configure_windows_event_loop_policy()
        assert isinstance(
            asyncio.get_event_loop_policy(), asyncio.WindowsSelectorEventLoopPolicy
        )
    finally:
        asyncio.set_event_loop_policy(original_policy)


def test_configure_windows_event_loop_policy_noop_on_non_windows() -> None:
    with patch("app.core.event_loop.sys.platform", "linux"):
        with patch("app.core.event_loop.asyncio.set_event_loop_policy") as mock_set:
            configure_windows_event_loop_policy()
            mock_set.assert_not_called()


def test_create_event_loop_returns_selector_loop_on_win32() -> None:
    if sys.platform != "win32":
        return

    original_policy = asyncio.get_event_loop_policy()
    loop = create_event_loop()
    try:
        assert isinstance(loop, asyncio.SelectorEventLoop)
    finally:
        loop.close()
        asyncio.set_event_loop_policy(original_policy)
