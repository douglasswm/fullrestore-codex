"""Codex App Server adapter package.

Avoid importing service module eagerly to prevent circular imports with worker tasks.
"""

from __future__ import annotations

from typing import Any

__all__ = ["codex_appserver_service"]


def __getattr__(name: str) -> Any:
    """Lazy-export codex_appserver_service."""
    if name == "codex_appserver_service":
        from src.codex_appserver.service import codex_appserver_service

        return codex_appserver_service
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
