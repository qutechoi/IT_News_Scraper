"""linkedin.py 테스트 — best-effort 파서 + 가용성.

LinkedIn은 기본 비활성화·구조 변동이 심하므로 최소 계약만 검증한다.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from it_news_scraper.config import LinkedInSourceConfig, Person, RequestConfig
from it_news_scraper.sources.base import SourceUnavailable
from it_news_scraper.sources.linkedin import LinkedInSource, parse_activity

PERSON = Person(name="테스터", linkedin="test-user")
PAST = datetime(2000, 1, 1, tzinfo=timezone.utc)
COLLECTED = datetime(2026, 7, 4, 12, 0, tzinfo=timezone.utc)


def test_empty_html_no_crash():
    assert parse_activity("<html></html>", PERSON, PAST, COLLECTED) == []


def test_parses_embedded_commentary():
    html = (
        '<code>{"activityUrn":"urn:li:activity:123",'
        '"commentary":{"text":{"text":"Excited to launch our new AI product"}}}</code>'
    )
    posts = parse_activity(html, PERSON, PAST, COLLECTED)
    assert len(posts) == 1
    p = posts[0]
    assert p.platform == "linkedin"
    assert p.native_id == "urn:li:activity:123"
    assert "AI product" in p.text
    assert p.url.endswith("urn:li:activity:123")
    assert p.author.name == "테스터"


def test_missing_cookie_raises_unavailable():
    src = LinkedInSource(LinkedInSourceConfig(cookie_file="cookies/does_not_exist.json"), RequestConfig())
    with pytest.raises(SourceUnavailable, match="LinkedIn 쿠키 파일이 없습니다"):
        src.check_available()


def test_disabled_by_default():
    from it_news_scraper.config import load_settings

    assert load_settings().sources.linkedin.enabled is False
