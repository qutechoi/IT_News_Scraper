"""models.py 테스트."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from it_news_scraper.models import Author, Credit, Media, Metrics, Post


def _post(**over) -> Post:
    base = dict(
        id=Post.make_id("bluesky", "abc"),
        platform="bluesky",
        native_id="abc",
        author=Author(name="X", handle="x.bsky.social", profile_url="https://bsky.app/profile/x"),
        url="https://bsky.app/profile/x/post/1",
        text="hello",
        created_at=datetime(2026, 7, 4, 1, 0, tzinfo=timezone.utc),
        collected_at=datetime(2026, 7, 4, 12, 0, tzinfo=timezone.utc),
    )
    base.update(over)
    return Post(**base)


def test_make_id_stable_and_short():
    a = Post.make_id("x", "12345")
    b = Post.make_id("x", "12345")
    assert a == b
    assert len(a) == 16
    assert Post.make_id("threads", "12345") != a


def test_naive_datetime_rejected():
    with pytest.raises(ValidationError):
        _post(created_at=datetime(2026, 7, 4, 1, 0))  # naive


def test_aware_non_utc_normalized_to_utc():
    from zoneinfo import ZoneInfo

    p = _post(created_at=datetime(2026, 7, 4, 10, 0, tzinfo=ZoneInfo("Asia/Seoul")))
    assert p.created_at.utcoffset().total_seconds() == 0
    assert p.created_at.hour == 1  # KST 10:00 == UTC 01:00


def test_media_requires_credit():
    with pytest.raises(ValidationError):
        Media(type="image", url="https://cdn/x.jpg")  # credit 누락


def test_media_roundtrip_with_credit():
    m = Media(
        type="image",
        url="https://cdn/x.jpg",
        credit=Credit(
            author_name="CHOI", author_handle="choi.openai",
            platform="threads", source_post_url="https://threads.net/@choi.openai/post/1",
        ),
    )
    p = _post(media=[m])
    dumped = p.model_dump_json()
    restored = Post.model_validate_json(dumped)
    assert restored.media[0].credit.author_handle == "choi.openai"
    assert restored.media[0].local_path is None


def test_defaults():
    p = _post()
    assert p.metrics == Metrics()
    assert p.media == []
    assert p.topics == []
    assert p.is_repost is False
