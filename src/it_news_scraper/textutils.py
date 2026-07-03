"""텍스트/시간 유틸리티 — 발췌, HTML 제거, URL 추출, KST 변환."""

from __future__ import annotations

import re
from datetime import datetime
from html import unescape
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

_URL_RE = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)
_WS_RE = re.compile(r"\s+")
# 플랫폼 자체 도메인 — external_links에서 제외
_PLATFORM_HOSTS = (
    "twitter.com", "x.com", "t.co",
    "threads.net", "threads.com", "instagram.com",
    "bsky.app", "bsky.social",
    "linkedin.com", "lnkd.in",
)


class _TextExtractor(HTMLParser):
    """HTML에서 표시 텍스트만 추출."""

    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in ("br", "p", "div", "li"):
            self._parts.append("\n")

    @property
    def text(self) -> str:
        return "".join(self._parts)


def strip_html(html: str) -> str:
    """HTML 조각(RSS 요약 등)에서 순수 텍스트를 뽑아 공백 정리."""
    if not html:
        return ""
    parser = _TextExtractor()
    parser.feed(html)
    return normalize_ws(unescape(parser.text))


def normalize_ws(text: str) -> str:
    """연속 공백/줄바꿈을 단일 공백으로 접고 양끝 공백 제거."""
    return _WS_RE.sub(" ", text).strip()


def excerpt(text: str, length: int = 200) -> str:
    """줄바꿈을 공백으로 접은 뒤 length자까지 발췌(초과 시 …)."""
    flat = normalize_ws(text)
    if len(flat) <= length:
        return flat
    return flat[:length].rstrip() + "…"


def extract_urls(text: str, *, exclude_platform: bool = True) -> list[str]:
    """텍스트에서 http(s) URL을 순서 유지·중복 제거로 추출."""
    seen: set[str] = set()
    out: list[str] = []
    for raw in _URL_RE.findall(text or ""):
        url = raw.rstrip(".,;")
        if url in seen:
            continue
        if exclude_platform and _is_platform_host(url):
            continue
        seen.add(url)
        out.append(url)
    return out


def _is_platform_host(url: str) -> bool:
    m = re.match(r"https?://([^/]+)", url, re.IGNORECASE)
    if not m:
        return False
    host = m.group(1).lower()
    return any(host == h or host.endswith("." + h) for h in _PLATFORM_HOSTS)


def to_kst(dt: datetime, tz: str = "Asia/Seoul") -> datetime:
    """tz-aware datetime을 지정 타임존으로 변환."""
    return dt.astimezone(ZoneInfo(tz))


def day_local(dt: datetime, tz: str = "Asia/Seoul") -> str:
    """지정 타임존 기준 날짜 문자열 YYYY-MM-DD."""
    return to_kst(dt, tz).strftime("%Y-%m-%d")


_WEEKDAYS_KO = ["월", "화", "수", "목", "금", "토", "일"]


def format_kst(dt: datetime, tz: str = "Asia/Seoul", *, with_weekday: bool = False) -> str:
    """KST 표시 포맷. 예: '2026-07-04 21:05' 또는 '2026-07-04 (토)'."""
    local = to_kst(dt, tz)
    if with_weekday:
        return f"{local:%Y-%m-%d} ({_WEEKDAYS_KO[local.weekday()]})"
    return f"{local:%Y-%m-%d %H:%M}"
