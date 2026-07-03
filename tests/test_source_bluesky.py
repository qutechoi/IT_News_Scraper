"""bluesky.py 파서 테스트 (오프라인 픽스처)."""

from __future__ import annotations

from datetime import datetime, timezone

from it_news_scraper.config import BlueskySourceConfig, Person
from it_news_scraper.sources.bluesky import parse_author_feed

PERSON = Person(name="Ethan Mollick", bluesky="emollick.bsky.social")
PAST = datetime(2000, 1, 1, tzinfo=timezone.utc)
COLLECTED = datetime(2026, 7, 4, 12, 0, tzinfo=timezone.utc)


def _parse(feed, since=PAST, cfg=None):
    return parse_author_feed(feed, PERSON, since, cfg or BlueskySourceConfig(), COLLECTED)


def test_basic_normalization(bluesky_feed):
    posts = _parse(bluesky_feed)
    assert posts
    for p in posts:
        assert p.platform == "bluesky"
        assert p.collected_at == COLLECTED
        assert p.created_at.tzinfo is not None
        assert p.author.name == "Ethan Mollick"
        assert not p.is_reply  # include_replies=False 기본
        assert p.native_id.startswith("at://")


def test_image_media_has_credit(bluesky_feed):
    posts = _parse(bluesky_feed)
    with_img = [p for p in posts if any(m.type == "image" for m in p.media)]
    assert with_img, "픽스처에 이미지 포함 게시물이 있어야 함"
    m = next(m for m in with_img[0].media if m.type == "image")
    assert m.credit.platform == "bluesky"
    assert m.credit.author_handle == "emollick.bsky.social"
    assert m.credit.source_post_url.startswith("https://bsky.app/profile/emollick.bsky.social/post/")
    assert m.credit.author_name == "Ethan Mollick"
    assert m.url.startswith("https://cdn.bsky.app/")
    assert m.local_path is None  # 아직 다운로드 전


def test_since_filter_future_empty(bluesky_feed):
    assert _parse(bluesky_feed, since=datetime(2030, 1, 1, tzinfo=timezone.utc)) == []


def test_id_deterministic(bluesky_feed):
    a = [p.id for p in _parse(bluesky_feed)]
    b = [p.id for p in _parse(bluesky_feed)]
    assert a == b and len(a) == len(set(a))


def test_reposts_excluded_by_default(bluesky_feed):
    posts = _parse(bluesky_feed)
    assert all(not p.is_repost for p in posts)
