"""x_twitter.py 파서 테스트 (합성 GraphQL 픽스처).

주의: 이 픽스처는 알려진 X GraphQL 구조를 모방한 합성 데이터다. 실전 쿠키 확보 후
scripts/capture_fixture.py로 실제 페이로드를 받아 픽스처를 갱신·재검증할 것.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from it_news_scraper.config import Person
from it_news_scraper.sources.x_twitter import parse_user_tweets

PERSON = Person(name="Andrej Karpathy", x="karpathy")
PAST = datetime(2000, 1, 1, tzinfo=timezone.utc)
COLLECTED = datetime(2026, 7, 4, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def gql(fixtures_dir=None):
    from pathlib import Path

    path = Path(__file__).parent / "fixtures" / "x_usertweets_graphql.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _parse(gql, since=PAST):
    return parse_user_tweets(gql, PERSON, since, COLLECTED)


def test_parses_tweets(gql):
    posts = _parse(gql)
    ids = {p.native_id for p in posts}
    assert "1234567890" in ids  # TweetWithVisibilityResults 언래핑됨
    assert "999" in ids
    for p in posts:
        assert p.platform == "x"
        assert p.url.startswith("https://x.com/karpathy/status/")
        assert p.author.name == "Andrej Karpathy"


def test_metrics_and_views(gql):
    main = next(p for p in _parse(gql) if p.native_id == "1234567890")
    assert main.metrics.likes == 1200
    assert main.metrics.reposts == 300
    assert main.metrics.replies == 45
    assert main.metrics.views == 50000


def test_media_credit_and_links(gql):
    main = next(p for p in _parse(gql) if p.native_id == "1234567890")
    assert main.media
    m = main.media[0]
    assert m.type == "image"
    assert m.credit.platform == "x"
    assert m.credit.author_handle == "karpathy"
    assert m.credit.source_post_url == "https://x.com/karpathy/status/1234567890"
    assert m.url == "https://pbs.twimg.com/media/abc.jpg"
    assert "https://arxiv.org/abs/2607.001" in main.external_links


def test_reply_flag(gql):
    reply = next(p for p in _parse(gql) if p.native_id == "999")
    assert reply.is_reply is True


def test_cursor_entries_ignored(gql):
    posts = _parse(gql)
    assert all(p.native_id.isdigit() for p in posts)


def test_since_filter(gql):
    # 2026-07-01 이후만 → reply(6/30)와 pinned(6/1) 제외
    posts = _parse(gql, since=datetime(2026, 7, 1, tzinfo=timezone.utc))
    ids = {p.native_id for p in posts}
    assert "1234567890" in ids
    assert "999" not in ids


def test_id_deterministic(gql):
    assert [p.id for p in _parse(gql)] == [p.id for p in _parse(gql)]
