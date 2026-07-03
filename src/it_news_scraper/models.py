"""통일 데이터 모델 — 다운스트림 블로그 앱과의 계약.

모든 소스(X·Threads·Bluesky·LinkedIn·RSS)가 이 스키마로 정규화된다.
시간은 항상 tz-aware UTC로 저장하고, 표시 시점에만 KST로 변환한다.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

Platform = Literal["x", "threads", "bluesky", "linkedin", "rss"]
MediaType = Literal["image", "video", "gif", "link_card"]


def _ensure_utc(value: datetime) -> datetime:
    """naive datetime은 거부하고, tz-aware는 UTC로 정규화한다."""
    if value.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")
    return value.astimezone(timezone.utc)


class Author(BaseModel):
    """게시물 작성자. name은 config의 정식 이름을 우선한다."""

    name: str
    handle: str
    profile_url: str


class Metrics(BaseModel):
    """인게이지먼트 지표. None은 '플랫폼이 노출하지 않음'(예: RSS)을 뜻한다."""

    likes: int | None = None
    reposts: int | None = None
    replies: int | None = None
    views: int | None = None


class Credit(BaseModel):
    """미디어 출처. 다운로드 성공 여부와 무관하게 항상 채운다."""

    author_name: str
    author_handle: str
    platform: Platform
    source_post_url: str


class Media(BaseModel):
    """첨부 미디어. credit은 필수, local_path는 다운로드 성공 시에만 채운다."""

    type: MediaType
    url: str  # 원본 CDN URL
    local_path: str | None = None  # 다운로드된 상대경로 (output 루트 기준)
    alt_text: str | None = None
    width: int | None = None
    height: int | None = None
    credit: Credit


class Post(BaseModel):
    """정규화된 게시물 하나."""

    model_config = ConfigDict(extra="forbid")

    id: str
    platform: Platform
    native_id: str
    author: Author
    url: str
    text: str
    created_at: AwareDatetime
    collected_at: AwareDatetime
    metrics: Metrics = Field(default_factory=Metrics)
    media: list[Media] = Field(default_factory=list)
    external_links: list[str] = Field(default_factory=list)
    lang: str | None = None
    is_repost: bool = False
    is_reply: bool = False
    topics: list[str] = Field(default_factory=list)

    @field_validator("created_at", "collected_at")
    @classmethod
    def _utc(cls, v: datetime) -> datetime:
        return _ensure_utc(v)

    @staticmethod
    def make_id(platform: str, native_id: str) -> str:
        """(platform, native_id)로부터 안정적인 16자 hex id 생성."""
        digest = hashlib.sha256(f"{platform}:{native_id}".encode()).hexdigest()
        return digest[:16]


class SourceStats(BaseModel):
    """소스별 실행 통계 (실행 요약·runs 테이블에 기록)."""

    source: str
    people: int = 0
    fetched: int = 0
    new: int = 0
    updated: int = 0
    errors: list[str] = Field(default_factory=list)
    skipped_reason: str | None = None


class RunReport(BaseModel):
    """한 번의 collect 실행 전체 요약."""

    started_at: AwareDatetime
    finished_at: AwareDatetime | None = None
    stats: list[SourceStats] = Field(default_factory=list)
    total_new: int = 0
    affected_days: list[str] = Field(default_factory=list)
