"""textutils.py 테스트 — 발췌·HTML제거·URL추출·KST 경계."""

from __future__ import annotations

from datetime import datetime, timezone

from it_news_scraper.textutils import (
    day_local,
    excerpt,
    extract_urls,
    format_kst,
    strip_html,
)


def test_excerpt_flattens_and_truncates():
    text = "first line\n\nsecond   line"
    assert excerpt(text, 100) == "first line second line"
    assert excerpt("a" * 300, 200).endswith("…")
    assert len(excerpt("a" * 300, 200)) == 201  # 200 + …


def test_strip_html():
    html = "<p>Hello &amp; welcome</p><br><a href='x'>link</a>"
    assert strip_html(html) == "Hello & welcome link"


def test_extract_urls_dedup_and_platform_exclusion():
    text = "see https://example.com/a and https://example.com/a and https://x.com/user/status/1"
    urls = extract_urls(text)
    assert urls == ["https://example.com/a"]  # 중복 제거 + 플랫폼(x.com) 제외


def test_extract_urls_include_platform():
    text = "https://x.com/user/status/1"
    assert extract_urls(text, exclude_platform=False) == ["https://x.com/user/status/1"]


def test_kst_day_boundary():
    # UTC 15:00 == KST 익일 00:00
    before = datetime(2026, 7, 3, 14, 59, tzinfo=timezone.utc)
    after = datetime(2026, 7, 3, 15, 30, tzinfo=timezone.utc)
    assert day_local(before) == "2026-07-03"
    assert day_local(after) == "2026-07-04"


def test_format_kst():
    dt = datetime(2026, 7, 4, 0, 5, tzinfo=timezone.utc)  # KST 09:05
    assert format_kst(dt) == "2026-07-04 09:05"
    assert format_kst(dt, with_weekday=True) == "2026-07-04 (토)"
