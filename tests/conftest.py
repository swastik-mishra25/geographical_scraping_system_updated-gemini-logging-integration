"""Shared pytest fixtures keeping in-memory middleware state isolated across tests."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from app.services.security import reset_rate_limits


@pytest.fixture(autouse=True)
def _isolate_rate_limit_windows():
    reset_rate_limits()
    yield
    reset_rate_limits()
