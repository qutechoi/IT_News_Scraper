"""dedup.py 테스트 — 신규/갱신, 날짜별 복원."""

from __future__ import annotations

from datetime import datetime, timezone

from it_news_scraper.dedup import Store
from it_news_scraper.models import Author, Metrics, Post


def _post(native_id: str, likes: int = 10) -> Post:
    return Post(
        id=Post.make_id("bluesky", native_id),
        platform="bluesky",
        native_id=native_id,
        author=Author(name="X", handle="x", profile_url="https://bsky.app/profile/x"),
        url=f"https://bsky.app/post/{native_id}",
        text="hi",
        created_at=datetime(2026, 7, 3, 16, 0, tzinfo=timezone.utc),  # KST 07-04 01:00
        collected_at=datetime(2026, 7, 4, 12, 0, tzinfo=timezone.utc),
        metrics=Metrics(likes=likes, reposts=1, replies=0),
    )


def test_insert_then_update(tmp_path):
    with Store(tmp_path / "seen.db") as s:
        assert s.upsert(_post("a", likes=10), "2026-07-04") == "new"
        # 같은 id, 좋아요 증가 → updated
        assert s.upsert(_post("a", likes=50), "2026-07-04") == "updated"
        posts = s.get_day("2026-07-04")
        assert len(posts) == 1
        assert posts[0].metrics.likes == 50  # 갱신 반영


def test_get_day_and_days(tmp_path):
    with Store(tmp_path / "seen.db") as s:
        s.upsert(_post("a"), "2026-07-04")
        s.upsert(_post("b"), "2026-07-04")
        s.upsert(_post("c"), "2026-07-03")
        assert len(s.get_day("2026-07-04")) == 2
        assert s.days() == ["2026-07-03", "2026-07-04"]


def test_has(tmp_path):
    with Store(tmp_path / "seen.db") as s:
        pid = Post.make_id("bluesky", "a")
        assert not s.has(pid)
        s.upsert(_post("a"), "2026-07-04")
        assert s.has(pid)


def test_persistence_across_reopen(tmp_path):
    db = tmp_path / "seen.db"
    with Store(db) as s:
        s.upsert(_post("a"), "2026-07-04")
    with Store(db) as s2:
        assert s2.has(Post.make_id("bluesky", "a"))
