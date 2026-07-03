"""X(트위터) 소스 — 사용자 세션 쿠키 필요.

x.com/{handle}을 DynamicFetcher로 렌더하며, 페이지가 스스로 호출하는 UserTweets
GraphQL 응답을 capture_xhr로 가로채 파싱한다(회전하는 query ID 관리 불필요).
캡처가 비면 DOM(article[data-testid=tweet])로 폴백한다.

주의: X GraphQL JSON 경로는 변동성이 크다. 파서는 instructions/tweet_results를
재귀 탐색해 구조 변화에 견디도록 했으나, 최초 실전 적용 시 실제 쿠키로
`uv run python scripts/capture_fixture.py x <handle>` 를 돌려 픽스처로 확정할 것.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from dateutil import parser as dtparse
from scrapling.fetchers import DynamicFetcher

from ..config import Person, resolve_path
from ..cookies import load_cookies_for_browser
from ..models import Author, Credit, Media, Metrics, Post
from ..textutils import extract_urls
from .base import BaseSource, SourceUnavailable

log = logging.getLogger(__name__)

_MEDIA_TYPE = {"photo": "image", "video": "video", "animated_gif": "gif"}


def _find_all(obj, key: str, out: list) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                out.append(v)
            _find_all(v, key, out)
    elif isinstance(obj, list):
        for v in obj:
            _find_all(v, key, out)


def _dig(obj, path: list[str]):
    for p in path:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(p)
    return obj


def _screen_name(result: dict, fallback: str) -> str:
    names: list = []
    _find_all(result.get("core") or {}, "screen_name", names)
    return names[0] if names else fallback


def _extract_media(legacy: dict, credit: Credit) -> tuple[list[Media], list[str]]:
    media: list[Media] = []
    entities = (legacy.get("extended_entities") or legacy.get("entities") or {})
    for m in entities.get("media") or []:
        url = m.get("media_url_https")
        if not url:
            continue
        mtype = _MEDIA_TYPE.get(m.get("type", "photo"), "image")
        if mtype in ("video", "gif"):
            variants = _dig(m, ["video_info", "variants"]) or []
            mp4s = [v for v in variants if v.get("content_type") == "video/mp4" and v.get("url")]
            if mp4s:
                url = max(mp4s, key=lambda v: v.get("bitrate", 0))["url"]
        sizes = m.get("original_info") or {}
        media.append(Media(
            type=mtype, url=url,
            width=sizes.get("width"), height=sizes.get("height"), credit=credit,
        ))
    return media, []


def parse_user_tweets(
    data: dict, person: Person, since: datetime, collected_at: datetime,
) -> list[Post]:
    """UserTweets GraphQL 응답을 Post 리스트로 정규화(순수 함수)."""
    handle = person.x or ""
    instruction_lists: list = []
    _find_all(data, "instructions", instruction_lists)

    posts: list[Post] = []
    seen: set = set()
    for instructions in instruction_lists:
        if not isinstance(instructions, list):
            continue
        for ins in instructions:
            for entry in (ins.get("entries") or []) if isinstance(ins, dict) else []:
                if not str(entry.get("entryId", "")).startswith("tweet-"):
                    continue
                result = _dig(entry, ["content", "itemContent", "tweet_results", "result"])
                if not result:
                    continue
                if result.get("__typename") == "TweetWithVisibilityResults":
                    result = result.get("tweet") or result
                legacy = result.get("legacy") or {}
                if not legacy:
                    continue
                rest_id = result.get("rest_id") or legacy.get("id_str")
                if not rest_id or rest_id in seen:
                    continue
                seen.add(rest_id)

                created_raw = legacy.get("created_at")
                if not created_raw:
                    continue
                created_at = dtparse.parse(created_raw)
                if created_at.tzinfo is None:
                    created_at = created_at.replace(tzinfo=timezone.utc)
                if created_at < since:
                    continue

                screen = _screen_name(result, handle)
                url = f"https://x.com/{screen}/status/{rest_id}"
                text = legacy.get("full_text") or legacy.get("text") or ""
                credit = Credit(
                    author_name=person.name, author_handle=screen,
                    platform="x", source_post_url=url,
                )
                media, _ = _extract_media(legacy, credit)
                links = extract_urls(text)
                for u in _dig(legacy, ["entities", "urls"]) or []:
                    exp = u.get("expanded_url")
                    if exp and exp not in links:
                        links.append(exp)

                views = _dig(result, ["views", "count"])
                posts.append(Post(
                    id=Post.make_id("x", str(rest_id)),
                    platform="x",
                    native_id=str(rest_id),
                    author=Author(
                        name=person.name, handle=screen,
                        profile_url=f"https://x.com/{screen}",
                    ),
                    url=url,
                    text=text,
                    created_at=created_at,
                    collected_at=collected_at,
                    metrics=Metrics(
                        likes=legacy.get("favorite_count"),
                        reposts=legacy.get("retweet_count"),
                        replies=legacy.get("reply_count"),
                        views=int(views) if views and str(views).isdigit() else None,
                    ),
                    media=media,
                    external_links=links,
                    lang=legacy.get("lang"),
                    is_repost="retweeted_status_result" in legacy,
                    is_reply=bool(legacy.get("in_reply_to_status_id_str")),
                ))
    return posts


def _looks_like_login_wall(resp) -> bool:
    url = str(getattr(resp, "url", "") or "")
    if "/login" in url or "/i/flow/login" in url:
        return True
    page = resp.body if isinstance(resp.body, str) else (resp.body or b"").decode("utf-8", "replace")
    return "동의하고 계속하기" not in page and 'name="session[username_or_email]"' in page


class XSource(BaseSource):
    name = "x"
    requires_cookies = True

    def _cookie_path(self):
        return resolve_path(self.cfg.cookie_file)

    def _filter(self, posts: list[Post]) -> list[Post]:
        if self.cfg.include_reposts:
            return posts
        return [p for p in posts if not p.is_repost]

    def check_available(self) -> None:
        path = self._cookie_path()
        if not path.exists():
            raise SourceUnavailable(
                f"X 쿠키 파일이 없습니다: {path}. cookies/README.md를 보고 내보내 주세요."
            )

    def fetch_recent(self, person: Person, since: datetime) -> list[Post]:
        handle = person.x
        if not handle:
            return []
        cookies = load_cookies_for_browser(self._cookie_path(), domain=".x.com")
        # user_data_dir(영속 프로필)은 주입 쿠키와 충돌해 로그인이 풀리므로 쓰지 않는다.
        # UserTweets는 network_idle 이후 도착할 수 있어 wait_selector로 트윗 로드를 보장한다.
        resp = DynamicFetcher.fetch(
            f"https://x.com/{handle}",
            cookies=cookies,
            capture_xhr=r"UserTweets",
            wait_selector="article[data-testid='tweet']",
            headless=self.cfg.headless,
            network_idle=True,
            timeout=60000,
        )
        if _looks_like_login_wall(resp):
            raise SourceUnavailable(
                "X 세션 쿠키가 만료되었습니다. cookies/README.md를 보고 다시 내보내 주세요."
            )
        collected_at = datetime.now(timezone.utc)

        # 1차: 캡처된 UserTweets GraphQL
        for xhr in getattr(resp, "captured_xhr", None) or []:
            try:
                payload = xhr.json()
            except Exception:  # noqa: BLE001
                continue
            posts = parse_user_tweets(payload, person, since, collected_at)
            if posts:
                posts = self._filter(posts)
                log.debug("X @%s: via UserTweets XHR capture (%d건)", handle, len(posts))
                return posts

        # 2차: DOM 폴백
        posts = self._filter(_parse_dom(resp, person, since, collected_at))
        if not posts:
            log.warning("X @%s: GraphQL·DOM 모두 0건 — 구조 변경/차단 의심", handle)
        else:
            log.debug("X @%s: via DOM fallback (%d건)", handle, len(posts))
        return posts


def _parse_dom(resp, person: Person, since: datetime, collected_at: datetime) -> list[Post]:
    """DOM 폴백 — 캡처 실패 시 최소한의 트윗 추출(best-effort)."""
    handle = person.x or ""
    posts: list[Post] = []
    seen: set = set()
    try:
        articles = resp.css("article[data-testid='tweet']")
    except Exception:  # noqa: BLE001
        return posts
    for art in articles or []:
        try:
            time_el = art.css_first("time[datetime]") if hasattr(art, "css_first") else None
            if time_el is None:
                found = art.css("time[datetime]")
                time_el = found[0] if found else None
            if not time_el:
                continue
            created_at = dtparse.parse(time_el.attrib.get("datetime"))
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            if created_at < since:
                continue
            link = None
            for a in art.css("a[href*='/status/']"):
                href = a.attrib.get("href", "")
                if "/status/" in href and "/analytics" not in href:
                    link = href
                    break
            if not link:
                continue
            rest_id = link.rstrip("/").split("/status/")[-1].split("/")[0]
            if not rest_id.isdigit() or rest_id in seen:
                continue
            seen.add(rest_id)
            text_nodes = art.css("div[data-testid='tweetText']")
            text = text_nodes[0].get_all_text() if text_nodes else ""
            url = f"https://x.com{link}" if link.startswith("/") else link
            posts.append(Post(
                id=Post.make_id("x", rest_id),
                platform="x", native_id=rest_id,
                author=Author(name=person.name, handle=handle,
                              profile_url=f"https://x.com/{handle}"),
                url=url, text=text, created_at=created_at, collected_at=collected_at,
                metrics=Metrics(), external_links=extract_urls(text),
            ))
        except Exception:  # noqa: BLE001
            continue
    return posts
