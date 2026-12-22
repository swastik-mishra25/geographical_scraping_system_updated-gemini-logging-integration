"""Shared pytest fixtures keeping in-memory middleware state isolated across tests."""
from __future__ import annotations

import pytest

from app.services.security import reset_rate_limits


@pytest.fixture(autouse=True)
def _isolate_rate_limit_windows():
    reset_rate_limits()
    yield
    reset_rate_limits()
