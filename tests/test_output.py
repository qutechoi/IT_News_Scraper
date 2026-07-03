"""output.py 테스트 — JSON 스키마·digest 그룹화·이미지 출처·latest."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from it_news_scraper.config import Settings, load_topics
from it_news_scraper.models import Author, Credit, Media, Metrics, Post
from it_news_scraper.output import (
    build_digest_md,
    build_posts_json,
    refresh_latest,
    write_day,
)

NOW = datetime(2026, 7, 4, 12, 0, tzinfo=timezone.utc)
CREATED = datetime(2026, 7, 4, 1, 0, tzinfo=timezone.utc)  # KST 10:00 07-04


def _post(pid, topics, *, with_image=False, likes=100, text="새 LLM 모델 공개", platform="bluesky"):
    credit = Credit(
        author_name="테스터", author_handle="tester",
        platform=platform, source_post_url="https://example.com/p/1",
    )
    media = (
        [Media(type="image", url="https://cdn/x.jpg",
               local_path=f"2026-07-04/media/{pid}_0.jpg", credit=credit)]
        if with_image else []
    )
    return Post(
        id=pid, platform=platform, native_id=pid,
        author=Author(name="테스터", handle="tester", profile_url="u"),
        url="https://example.com/p/1", text=text,
        created_at=CREATED, collected_at=NOW,
        metrics=Metrics(likes=likes, reposts=1, replies=2), media=media, topics=topics,
    )


def _settings(tmp_path) -> Settings:
    return Settings(output_dir=str(tmp_path / "output"), state_db=str(tmp_path / "state.db"))


def test_posts_json_schema(tmp_path):
    d = build_posts_json("2026-07-04", [_post("a1", ["ai_llm"])], _settings(tmp_path), NOW)
    assert d["schema_version"] == 1
    assert d["date"] == "2026-07-04"
    assert d["date_timezone"] == "Asia/Seoul"
    assert d["post_count"] == 1
    assert d["source_counts"] == {"bluesky": 1}
    assert d["posts"][0]["topics"] == ["ai_llm"]


def test_digest_has_topic_image_and_credit(tmp_path):
    topics = load_topics()
    md = build_digest_md(
        "2026-07-04", [_post("a1", ["ai_llm"], with_image=True)], _settings(tmp_path), topics, NOW,
    )
    assert "## AI/LLM" in md
    assert "![" in md                       # 이미지 임베드
    assert "media/a1_0.jpg" in md           # 날짜 접두 제거된 상대경로
    assert "이미지 출처:" in md              # 출처 캡션
    assert "@tester" in md


def test_multilabel_post_appears_once(tmp_path):
    topics = load_topics()
    md = build_digest_md(
        "2026-07-04", [_post("a1", ["ai_llm", "semiconductor"])], _settings(tmp_path), topics, NOW,
    )
    assert md.count("https://example.com/p/1") == 1  # 첫 주제에만 노출


def test_rss_post_no_reactions_line(tmp_path):
    topics = load_topics()
    rss_post = Post(
        id="r1", platform="rss", native_id="r1",
        author=Author(name="블로거", handle="blog.example", profile_url="u"),
        url="https://blog.example/1", text="AI 규제 관련 글",
        created_at=CREATED, collected_at=NOW, metrics=Metrics(), topics=["policy_regulation"],
    )
    md = build_digest_md("2026-07-04", [rss_post], _settings(tmp_path), topics, NOW)
    assert "반응:" not in md  # 지표 없는 RSS는 반응 줄 생략


def test_write_day_and_refresh_latest(tmp_path):
    s = _settings(tmp_path)
    topics = load_topics()
    write_day("2026-07-03", [_post("old", ["ai_llm"])], s, topics, NOW)
    write_day("2026-07-04", [_post("new", ["ai_llm"])], s, topics, NOW)
    latest_day = refresh_latest(s)
    out = tmp_path / "output"
    assert (out / "2026-07-04" / "posts.json").exists()
    assert (out / "2026-07-04" / "digest.md").exists()
    assert latest_day == "2026-07-04"
    latest = json.loads((out / "latest.json").read_text(encoding="utf-8"))
    assert latest["date"] == "2026-07-04"


def test_write_day_idempotent(tmp_path):
    s = _settings(tmp_path)
    topics = load_topics()
    posts = [_post("a1", ["ai_llm"])]
    write_day("2026-07-04", posts, s, topics, NOW)
    first = (tmp_path / "output" / "2026-07-04" / "posts.json").read_text(encoding="utf-8")
    write_day("2026-07-04", posts, s, topics, NOW)
    second = (tmp_path / "output" / "2026-07-04" / "posts.json").read_text(encoding="utf-8")
    assert first == second
