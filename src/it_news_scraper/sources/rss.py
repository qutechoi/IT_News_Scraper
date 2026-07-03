"""RSS/Atom 소스 — 개인 블로그 피드(가장 신뢰도 높은 무인증 소스)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from time import struct_time
from urllib.parse import urlparse

import feedparser
from scrapling.fetchers import Fetcher

from ..config import Person, RssSourceConfig
from ..models import Author, Metrics, Post
from ..textutils import extract_urls, strip_html
from .base import BaseSource

log = logging.getLogger(__name__)


def _struct_to_utc(st: struct_time) -> datetime:
    # feedparser는 *_parsed를 UTC struct_time으로 정규화한다.
    return datetime(*st[:6], tzinfo=timezone.utc)


def _domain(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.")


def parse_feed(
    raw: bytes,
    person: Person,
    since: datetime,
    cfg: RssSourceConfig,
    collected_at: datetime,
) -> list[Post]:
    """RSS/Atom 바이트를 Post 리스트로 정규화(순수 함수)."""
    parsed = feedparser.parse(raw)
    site_link = parsed.feed.get("link") or (person.rss or "")
    handle = _domain(site_link) or _domain(person.rss or "")
    posts: list[Post] = []

    for entry in parsed.entries[: cfg.max_entries]:
        st = entry.get("published_parsed") or entry.get("updated_parsed")
        if not st:
            log.warning("RSS %s: 날짜 없는 항목 건너뜀 (%s)", handle, entry.get("link"))
            continue
        created_at = _struct_to_utc(st)
        if created_at < since:
            continue

        link = entry.get("link") or ""
        native_id = entry.get("id") or link
        if not native_id:
            continue
        title = (entry.get("title") or "").strip()
        summary = strip_html(entry.get("summary") or entry.get("description") or "")
        text = f"{title}\n\n{summary}".strip() if summary else title

        posts.append(Post(
            id=Post.make_id("rss", native_id),
            platform="rss",
            native_id=native_id,
            author=Author(
                name=person.name,
                handle=handle,
                profile_url=site_link or (person.rss or ""),
            ),
            url=link,
            text=text,
            created_at=created_at,
            collected_at=collected_at,
            metrics=Metrics(),  # RSS는 인게이지먼트 지표 없음
            external_links=extract_urls(text),
        ))
    return posts


class RssSource(BaseSource):
    name = "rss"

    def fetch_recent(self, person: Person, since: datetime) -> list[Post]:
        url = person.rss
        if not url:
            return []
        resp = Fetcher.get(
            url,
            timeout=self.req.timeout_seconds,
            retries=self.req.retries,
            retry_delay=self.req.retry_delay_seconds,
            stealthy_headers=True,
            follow_redirects=True,
        )
        if resp.status != 200:
            raise RuntimeError(f"RSS {url}: HTTP {resp.status}")
        collected_at = datetime.now(timezone.utc)
        raw = resp.body if isinstance(resp.body, bytes) else str(resp.body).encode("utf-8")
        return parse_feed(raw, person, since, self.cfg, collected_at)
