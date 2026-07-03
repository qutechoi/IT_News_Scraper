"""Bluesky 소스 — 완전 공개 AT Protocol API(인증 불필요).

GET https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed
"""

from __future__ import annotations

from datetime import datetime, timezone

from dateutil import parser as dtparse
from scrapling.fetchers import Fetcher

from ..config import BlueskySourceConfig, Person
from ..models import Author, Credit, Media, Metrics, Post
from ..textutils import extract_urls
from .base import BaseSource

API_URL = "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed"


def _post_url(handle: str, uri: str) -> str:
    rkey = uri.rsplit("/", 1)[-1]
    return f"https://bsky.app/profile/{handle}/post/{rkey}"


def _extract_media(embed: dict, credit: Credit) -> list[Media]:
    if not embed:
        return []
    et = embed.get("$type", "")
    out: list[Media] = []
    if et.startswith("app.bsky.embed.images"):
        for img in embed.get("images", []):
            ar = img.get("aspectRatio") or {}
            url = img.get("fullsize")
            if not url:
                continue
            out.append(Media(
                type="image", url=url, alt_text=(img.get("alt") or None),
                width=ar.get("width"), height=ar.get("height"), credit=credit,
            ))
    elif et.startswith("app.bsky.embed.video"):
        url = embed.get("playlist") or embed.get("thumbnail")
        if url:
            ar = embed.get("aspectRatio") or {}
            out.append(Media(
                type="video", url=url,
                width=ar.get("width"), height=ar.get("height"), credit=credit,
            ))
    elif et.startswith("app.bsky.embed.external"):
        ext = embed.get("external") or {}
        thumb = ext.get("thumb")
        if thumb:
            out.append(Media(
                type="link_card", url=thumb,
                alt_text=(ext.get("title") or None), credit=credit,
            ))
    elif et.startswith("app.bsky.embed.recordWithMedia"):
        out.extend(_extract_media(embed.get("media") or {}, credit))
    return out


def parse_author_feed(
    data: dict,
    person: Person,
    since: datetime,
    cfg: BlueskySourceConfig,
    collected_at: datetime,
) -> list[Post]:
    """getAuthorFeed 응답을 Post 리스트로 정규화(순수 함수)."""
    handle = person.bluesky or ""
    posts: list[Post] = []
    for item in data.get("feed", []):
        post = item.get("post") or {}
        record = post.get("record") or {}
        is_repost = "reason" in item and "reasonRepost" in (item["reason"].get("$type", ""))
        is_reply = "reply" in item or "reply" in record
        if is_repost and not cfg.include_reposts:
            continue
        if is_reply and not cfg.include_replies:
            continue

        created_raw = record.get("createdAt")
        if not created_raw:
            continue
        created_at = dtparse.isoparse(created_raw)
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        if created_at < since:
            continue

        uri = post.get("uri") or ""
        author_meta = post.get("author") or {}
        actual_handle = author_meta.get("handle") or handle
        url = _post_url(actual_handle, uri)
        credit = Credit(
            author_name=person.name,
            author_handle=actual_handle,
            platform="bluesky",
            source_post_url=url,
        )

        text = record.get("text") or ""
        embed = post.get("embed") or {}
        links = extract_urls(text)
        if embed.get("$type", "").startswith("app.bsky.embed.external"):
            ext_uri = (embed.get("external") or {}).get("uri")
            if ext_uri and ext_uri not in links:
                links.append(ext_uri)

        langs = record.get("langs") or []
        posts.append(Post(
            id=Post.make_id("bluesky", uri),
            platform="bluesky",
            native_id=uri,
            author=Author(
                name=person.name,
                handle=actual_handle,
                profile_url=f"https://bsky.app/profile/{actual_handle}",
            ),
            url=url,
            text=text,
            created_at=created_at,
            collected_at=collected_at,
            metrics=Metrics(
                likes=post.get("likeCount"),
                reposts=post.get("repostCount"),
                replies=post.get("replyCount"),
                views=None,
            ),
            media=_extract_media(embed, credit),
            external_links=links,
            lang=(langs[0] if langs else None),
            is_repost=is_repost,
            is_reply=is_reply,
        ))
    return posts


class BlueskySource(BaseSource):
    name = "bluesky"

    def fetch_recent(self, person: Person, since: datetime) -> list[Post]:
        handle = person.bluesky
        if not handle:
            return []
        resp = Fetcher.get(
            API_URL,
            params={
                "actor": handle,
                "limit": self.cfg.limit,
                "filter": "posts_and_author_threads",
            },
            timeout=self.req.timeout_seconds,
            retries=self.req.retries,
            retry_delay=self.req.retry_delay_seconds,
            stealthy_headers=True,
        )
        if resp.status != 200:
            raise RuntimeError(f"Bluesky {handle}: HTTP {resp.status}")
        collected_at = datetime.now(timezone.utc)
        return parse_author_feed(resp.json(), person, since, self.cfg, collected_at)
