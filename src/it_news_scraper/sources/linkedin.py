"""LinkedIn 소스 — best-effort, 기본 비활성화.

경고: LinkedIn은 안티봇·법적 제약이 가장 강한 플랫폼이다. ToS는 무단 스크래핑을
금지하므로, 이 모듈은 기본 비활성화이며 사용자가 자기 책임으로 켜야 한다.
헤드리스 브라우저는 자주 차단되고 페이지 구조도 난독화되어 자주 바뀐다.

동작 방식: 사용자의 li_at 쿠키로 recent-activity 페이지를 StealthyFetcher로 렌더한
뒤, 임베드된 JSON(<code> 블록)에서 게시물 텍스트를 best-effort로 추출한다. 모든
실패는 소프트(빈 리스트)로 처리해 다른 소스 수집을 막지 않는다. 실전 적용 시
scripts/capture_fixture.py에 준하는 캡처로 파서를 실제 구조에 맞춰 다듬어야 한다.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from html import unescape

from ..config import Person, resolve_path
from ..cookies import load_cookies_for_browser
from ..models import Author, Metrics, Post
from ..textutils import normalize_ws
from .base import BaseSource, SourceUnavailable

log = logging.getLogger(__name__)

ACTIVITY_URL = "https://www.linkedin.com/in/{slug}/recent-activity/all/"
_CODE_RE = re.compile(r"<code[^>]*>(.*?)</code>", re.DOTALL)


def parse_activity(html: str, person: Person, since: datetime, collected_at: datetime) -> list[Post]:
    """recent-activity HTML에서 게시물을 best-effort 추출(순수 함수).

    LinkedIn 임베드 구조는 난독화·변동이 심하다. commentary 텍스트와 활동 URN을
    찾을 수 있는 만큼만 추출하고, 실패 시 빈 리스트를 반환한다.
    """
    slug = person.linkedin or ""
    posts: list[Post] = []
    seen: set = set()
    for block in _CODE_RE.findall(html):
        if "commentary" not in block and "activityUrn" not in block:
            continue
        data = None
        for candidate in (block, unescape(block)):
            try:
                data = json.loads(candidate)
                break
            except (json.JSONDecodeError, ValueError):
                continue
        if data is None:
            continue
        for urn, text in _iter_updates(data):
            if urn in seen or not text:
                continue
            seen.add(urn)
            url = f"https://www.linkedin.com/feed/update/{urn}"
            posts.append(Post(
                id=Post.make_id("linkedin", urn),
                platform="linkedin",
                native_id=urn,
                author=Author(
                    name=person.name, handle=slug,
                    profile_url=f"https://www.linkedin.com/in/{slug}",
                ),
                url=url,
                text=normalize_ws(text),
                created_at=collected_at,  # LinkedIn 임베드는 정확한 타임스탬프가 불안정
                collected_at=collected_at,
                metrics=Metrics(),
            ))
    return posts


def _iter_updates(obj, urn=None):
    """중첩 dict에서 (activityUrn, commentary 텍스트) 쌍을 재귀 수집."""
    if isinstance(obj, dict):
        cur = obj.get("activityUrn") or obj.get("updateMetadata", {}).get("urn") or urn
        commentary = obj.get("commentary")
        if isinstance(commentary, dict):
            text = _dig_text(commentary)
            if cur and text:
                yield cur, text
        for v in obj.values():
            yield from _iter_updates(v, cur)
    elif isinstance(obj, list):
        for v in obj:
            yield from _iter_updates(v, urn)


def _dig_text(commentary: dict) -> str | None:
    text = commentary.get("text")
    if isinstance(text, dict):
        return text.get("text")
    return text if isinstance(text, str) else None


class LinkedInSource(BaseSource):
    name = "linkedin"
    requires_cookies = True

    def check_available(self) -> None:
        path = resolve_path(self.cfg.cookie_file)
        if not path.exists():
            raise SourceUnavailable(
                f"LinkedIn 쿠키 파일이 없습니다: {path}. cookies/README.md 참고 "
                "(LinkedIn은 기본 비활성화이며 ToS 위반 위험이 있습니다)"
            )

    def fetch_recent(self, person: Person, since: datetime) -> list[Post]:
        slug = person.linkedin
        if not slug:
            return []
        from scrapling.fetchers import StealthyFetcher

        cookies = load_cookies_for_browser(resolve_path(self.cfg.cookie_file), domain=".linkedin.com")
        resp = StealthyFetcher.fetch(
            ACTIVITY_URL.format(slug=slug),
            cookies=cookies,
            headless=True,
            network_idle=True,
            timeout=60000,
        )
        if resp.status != 200:
            raise RuntimeError(f"LinkedIn {slug}: HTTP {resp.status}")
        page = resp.body if isinstance(resp.body, str) else resp.body.decode("utf-8", "replace")
        collected_at = datetime.now(timezone.utc)
        posts = parse_activity(page, person, since, collected_at)
        if not posts:
            log.warning("LinkedIn %s: 0건 — 로그인 벽/구조 변경 가능(best-effort)", slug)
        return posts
