"""Windows-compatible asyncio event-loop helpers for Psycopg 3 async mode."""

from __future__ import annotations

import asyncio
import sys


def configure_windows_event_loop_policy() -> None:
    """Use SelectorEventLoopPolicy on Windows; leave other platforms unchanged."""
    if sys.platform == "win32":
        policy = asyncio.get_event_loop_policy()
        if not isinstance(policy, asyncio.WindowsSelectorEventLoopPolicy):
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def create_event_loop() -> asyncio.AbstractEventLoop:
    """Uvicorn loop factory that ensures SelectorEventLoop on Windows.

    Uvicorn 0.54+ defaults to ``asyncio.ProactorEventLoop`` on Windows via
    ``uvicorn.loops.asyncio.asyncio_loop_factory`` before importing the ASGI
    app, bypassing ``asyncio.set_event_loop_policy`` calls inside ``app.main``.
    Passing ``--loop app.core.event_loop:create_event_loop`` ensures a
    Psycopg-compatible ``SelectorEventLoop`` is created on Windows while
    preserving default loop creation on Linux and macOS.
    """
    configure_windows_event_loop_policy()
    return asyncio.new_event_loop()
