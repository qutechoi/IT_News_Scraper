"""rss.py 파서 테스트 (오프라인 픽스처, Atom + RSS2)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from it_news_scraper.config import Person, RssSourceConfig
from it_news_scraper.sources.rss import parse_feed

PAST = datetime(2000, 1, 1, tzinfo=timezone.utc)
COLLECTED = datetime(2026, 7, 4, 12, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "fname,name,url",
    [
        ("rss_atom_sample.xml", "Simon Willison", "https://simonwillison.net/atom/everything/"),
        ("rss2_sample.xml", "Nathan Lambert", "https://www.interconnects.ai/feed"),
    ],
)
def test_parse_formats(fixtures_dir, fname, name, url):
    raw = (fixtures_dir / fname).read_bytes()
    person = Person(name=name, rss=url)
    posts = parse_feed(raw, person, PAST, RssSourceConfig(max_entries=50), COLLECTED)
    assert posts
    for p in posts:
        assert p.platform == "rss"
        assert p.author.name == name
        assert p.url
        assert p.created_at.tzinfo is not None
        # RSS는 인게이지먼트 지표가 없음
        assert p.metrics.likes is None
        assert p.metrics.reposts is None
        assert p.metrics.replies is None
        assert p.media == []


def test_max_entries(fixtures_dir):
    raw = (fixtures_dir / "rss_atom_sample.xml").read_bytes()
    person = Person(name="Simon Willison", rss="https://simonwillison.net/atom/everything/")
    posts = parse_feed(raw, person, PAST, RssSourceConfig(max_entries=3), COLLECTED)
    assert len(posts) <= 3


def test_since_future_empty(fixtures_dir):
    raw = (fixtures_dir / "rss_atom_sample.xml").read_bytes()
    person = Person(name="Simon Willison", rss="https://simonwillison.net/atom/everything/")
    future = datetime(2035, 1, 1, tzinfo=timezone.utc)
    assert parse_feed(raw, person, future, RssSourceConfig(), COLLECTED) == []


def test_id_deterministic(fixtures_dir):
    raw = (fixtures_dir / "rss_atom_sample.xml").read_bytes()
    person = Person(name="Simon Willison", rss="https://simonwillison.net/atom/everything/")
    a = [p.id for p in parse_feed(raw, person, PAST, RssSourceConfig(), COLLECTED)]
    b = [p.id for p in parse_feed(raw, person, PAST, RssSourceConfig(), COLLECTED)]
    assert a == b and len(a) == len(set(a))
