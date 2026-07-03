"""Threads 소스 — 공개 프로필(무인증).

threads.net은 threads.com으로 리다이렉트되며, 초기 게시물 데이터를 HTML의
<script type="application/json"> 임베드 JSON(thread_items)에 서버사이드 렌더링한다.
따라서 페이지를 렌더한 뒤 임베드 JSON을 파싱하는 것이 1차 경로다(GraphQL query ID
관리 불필요). 정확한 JSON 경로는 변동될 수 있어 재귀 탐색으로 thread_items를 찾는다.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Iterator

from scrapling.fetchers import DynamicFetcher

from ..config import Person, ThreadsSourceConfig
from ..models import Author, Credit, Media, Metrics, Post
from ..textutils import extract_urls
from .base import BaseSource

log = logging.getLogger(__name__)

PROFILE_URL = "https://www.threads.com/@{handle}"
_SCRIPT_RE = re.compile(
    r'<script type="application/json"[^>]*>(.*?)</script>', re.DOTALL
)


def _find_all(obj, key: str, out: list) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key and isinstance(v, list):
                out.append(v)
            _find_all(v, key, out)
    elif isinstance(obj, list):
        for v in obj:
            _find_all(v, key, out)


def _iter_posts(html: str) -> Iterator[dict]:
    """임베드 JSON에서 고유한 post 객체를 순회(pk 기준 dedup)."""
    seen: set = set()
    for script in _SCRIPT_RE.findall(html):
        if "thread_items" not in script:
            continue
        try:
            data = json.loads(script)
        except (json.JSONDecodeError, ValueError):
            continue
        blocks: list = []
        _find_all(data, "thread_items", blocks)
        for block in blocks:
            for item in block:
                post = item.get("post") if isinstance(item, dict) else None
                pk = post.get("pk") if post else None
                if pk and pk not in seen:
                    seen.add(pk)
                    yield post


def _best_candidate(image_versions2: dict | None) -> dict | None:
    cands = (image_versions2 or {}).get("candidates") or []
    return cands[0] if cands else None  # 첫 후보가 최대 해상도


def _extract_media(post: dict, credit: Credit) -> list[Media]:
    mt = post.get("media_type")
    out: list[Media] = []
    if mt == 8:  # 캐러셀
        for item in post.get("carousel_media") or []:
            cand = _best_candidate(item.get("image_versions2"))
            if cand:
                out.append(Media(
                    type="image", url=cand["url"],
                    width=cand.get("width"), height=cand.get("height"), credit=credit,
                ))
    elif mt == 2:  # 비디오
        vids = post.get("video_versions") or []
        if vids and vids[0].get("url"):
            out.append(Media(type="video", url=vids[0]["url"], credit=credit))
    else:  # 이미지(1) 등
        cand = _best_candidate(post.get("image_versions2"))
        if cand:
            out.append(Media(
                type="image", url=cand["url"],
                width=cand.get("width"), height=cand.get("height"), credit=credit,
            ))
    return out


def parse_profile(
    html: str,
    person: Person,
    since: datetime,
    cfg: ThreadsSourceConfig,
    collected_at: datetime,
) -> list[Post]:
    """Threads 프로필 HTML을 Post 리스트로 정규화(순수 함수)."""
    posts: list[Post] = []
    for post in _iter_posts(html):
        taken_at = post.get("taken_at")
        if not taken_at:
            continue
        created_at = datetime.fromtimestamp(taken_at, tz=timezone.utc)
        if created_at < since:
            continue

        code = post.get("code")
        if not code:
            continue
        user = post.get("user") or {}
        username = user.get("username") or (person.threads or "")
        url = f"https://www.threads.com/@{username}/post/{code}"
        caption = post.get("caption") or {}
        text = caption.get("text") or ""
        tpai = post.get("text_post_app_info") or {}

        credit = Credit(
            author_name=person.name,
            author_handle=username,
            platform="threads",
            source_post_url=url,
        )
        links = extract_urls(text)
        lp = tpai.get("link_preview_attachment") or {}
        if lp.get("url") and lp["url"] not in links:
            links.append(lp["url"])

        posts.append(Post(
            id=Post.make_id("threads", str(post.get("pk"))),
            platform="threads",
            native_id=str(post.get("pk")),
            author=Author(
                name=person.name,
                handle=username,
                profile_url=f"https://www.threads.com/@{username}",
            ),
            url=url,
            text=text,
            created_at=created_at,
            collected_at=collected_at,
            metrics=Metrics(
                likes=post.get("like_count"),
                reposts=tpai.get("repost_count"),
                replies=tpai.get("direct_reply_count"),
                views=None,
            ),
            media=_extract_media(post, credit),
            external_links=links,
            lang=post.get("detected_language"),
            is_reply=bool(tpai.get("is_reply")),
        ))
    return posts


class ThreadsSource(BaseSource):
    name = "threads"

    def fetch_recent(self, person: Person, since: datetime) -> list[Post]:
        handle = person.threads
        if not handle:
            return []
        resp = DynamicFetcher.fetch(
            PROFILE_URL.format(handle=handle),
            headless=self.cfg.headless,
            network_idle=True,
            timeout=45000,
            extra_headers={"Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8"},
        )
        if resp.status != 200:
            raise RuntimeError(f"Threads @{handle}: HTTP {resp.status}")
        page = resp.body if isinstance(resp.body, str) else resp.body.decode("utf-8", "replace")
        collected_at = datetime.now(timezone.utc)
        posts = parse_profile(page, person, since, self.cfg, collected_at)
        if not posts and "thread_items" not in page:
            log.warning(
                "Threads @%s: 게시물 파싱 0건 — 로그인 벽/구조 변경 의심", handle
            )
        return posts
