"""공통 테스트 픽스처."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


def load_fixture_json(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def bluesky_feed() -> dict:
    return load_fixture_json("bluesky_author_feed.json")


@pytest.fixture
def now_utc() -> datetime:
    return datetime(2026, 7, 4, 12, 0, tzinfo=timezone.utc)
