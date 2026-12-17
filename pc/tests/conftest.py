"""Fixtures for the worker tests. `bridge` starts bridge.py as the desktop app does (harness.py)."""
from pathlib import Path
import sys

import pytest

sys.path.append(str(Path(__file__).resolve().parents[1]))

import harness  # noqa: E402


@pytest.fixture(scope="session")
def client_binary():
    """The native client, built once per test run with its fake backends."""
    return harness.build_client()


@pytest.fixture
def bridge(client_binary, tmp_path):
    b = harness.Bridge(client_binary, tmp_path)
    yield b
    b.close()
