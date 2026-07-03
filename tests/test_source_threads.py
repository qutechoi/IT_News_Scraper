"""threads.py 파서 테스트 (오프라인 픽스처 — choi.openai)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from it_news_scraper.config import Person, ThreadsSourceConfig
from it_news_scraper.sources.threads import parse_profile

PERSON = Person(name="CHOI", threads="choi.openai")
PAST = datetime(2000, 1, 1, tzinfo=timezone.utc)
COLLECTED = datetime(2026, 7, 4, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def html() -> str:
    from pathlib import Path

    path = Path(__file__).parent / "fixtures" / "threads_choi_openai.html"
    return path.read_text(encoding="utf-8")


def _parse(html, since=PAST):
    return parse_profile(html, PERSON, since, ThreadsSourceConfig(), COLLECTED)


def test_basic_parse(html):
    posts = _parse(html)
    assert len(posts) >= 5
    for p in posts:
        assert p.platform == "threads"
        assert p.author.name == "CHOI"
        assert p.created_at.tzinfo is not None
        assert p.url.startswith("https://www.threads.com/@")
        assert p.native_id.isdigit()


def test_korean_text_and_metrics(html):
    posts = _parse(html)
    p = posts[0]
    assert p.text  # 캡션 텍스트 존재
    assert p.metrics.likes is not None
    assert p.metrics.replies is not None
    assert p.lang == "ko_KR"


def test_media_has_credit(html):
    posts = _parse(html)
    with_media = [p for p in posts if p.media]
    assert with_media
    m = with_media[0].media[0]
    assert m.credit.platform == "threads"
    assert m.credit.author_handle == "choi.openai"
    assert m.credit.source_post_url.startswith("https://www.threads.com/@choi.openai/post/")
    assert m.local_path is None
    assert m.type in ("image", "video")


def test_dedup_by_pk(html):
    posts = _parse(html)
    ids = [p.id for p in posts]
    assert len(ids) == len(set(ids))  # pk 기준 중복 없음


def test_since_filter_future_empty(html):
    assert _parse(html, since=datetime(2030, 1, 1, tzinfo=timezone.utc)) == []


def test_id_deterministic(html):
    a = [p.id for p in _parse(html)]
    b = [p.id for p in _parse(html)]
    assert a == b


def test_empty_html_no_crash():
    assert parse_profile("<html></html>", PERSON, PAST, ThreadsSourceConfig(), COLLECTED) == []
