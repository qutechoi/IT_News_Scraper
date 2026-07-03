"""config.py 테스트 — YAML 로드·검증."""

from __future__ import annotations

import pytest

from it_news_scraper.config import (
    PeopleConfig,
    Settings,
    load_people,
    load_settings,
    load_topics,
)


def test_load_settings_defaults():
    s = load_settings()
    assert s.timezone == "Asia/Seoul"
    assert s.sources.bluesky.enabled is True
    assert s.sources.linkedin.enabled is False
    assert s.media.download is True
    assert "image" in s.media.types


def test_settings_resolve_relative_path():
    s = Settings()
    resolved = s.resolve("output")
    assert resolved.is_absolute()
    assert resolved.name == "output"


def test_load_people_has_seed():
    people = load_people()
    names = {p.name for p in people}
    assert "Simon Willison" in names
    assert "CHOI" in names  # 사용자 지정 Threads 계정
    choi = next(p for p in people if p.name == "CHOI")
    assert choi.threads == "choi.openai"
    assert choi.platforms() == ["threads"]


def test_people_duplicate_name_rejected():
    with pytest.raises(ValueError, match="중복된 이름"):
        PeopleConfig.model_validate(
            {"people": [{"name": "A", "x": "a"}, {"name": "A", "x": "b"}]}
        )


def test_person_handle_for():
    people = load_people()
    simon = next(p for p in people if p.name == "Simon Willison")
    assert simon.handle_for("bluesky") == "simonwillison.net"
    assert simon.handle_for("linkedin") is None


def test_load_topics():
    t = load_topics()
    assert t.fallback == "general"
    assert t.label("ai_llm") == "AI/LLM"
    assert t.label("general") == "일반"
    # 정의 순서 + fallback 마지막
    assert t.order()[-1] == "general"
    assert t.order()[0] == "ai_llm"
