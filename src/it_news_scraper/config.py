"""설정 로딩 — settings.yaml / people.yaml / topics.yaml을 pydantic으로 검증.

상대경로는 프로젝트 루트(PROJECT_ROOT) 기준으로 해석하므로, cron/launchd가
임의의 cwd에서 실행해도 output·state·cookies 경로가 안정적으로 잡힌다.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator

# src/it_news_scraper/config.py → parents[2] == 프로젝트 루트
PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"


def resolve_path(path: str | Path) -> Path:
    """상대경로를 프로젝트 루트 기준 절대경로로 (소스 모듈에서 settings 없이 사용)."""
    p = Path(path)
    return p if p.is_absolute() else PROJECT_ROOT / p


# ---- 소스별 설정 -------------------------------------------------------------


class BlueskySourceConfig(BaseModel):
    enabled: bool = True
    limit: int = 50
    include_reposts: bool = False
    include_replies: bool = False


class RssSourceConfig(BaseModel):
    enabled: bool = True
    max_entries: int = 20


class ThreadsSourceConfig(BaseModel):
    enabled: bool = True
    headless: bool = True


class XSourceConfig(BaseModel):
    enabled: bool = True
    headless: bool = True
    cookie_file: str = "cookies/x.json"
    include_reposts: bool = False
    delay_seconds: tuple[float, float] = (4.0, 8.0)


class LinkedInSourceConfig(BaseModel):
    enabled: bool = False
    cookie_file: str = "cookies/linkedin.json"


class SourcesConfig(BaseModel):
    bluesky: BlueskySourceConfig = Field(default_factory=BlueskySourceConfig)
    rss: RssSourceConfig = Field(default_factory=RssSourceConfig)
    threads: ThreadsSourceConfig = Field(default_factory=ThreadsSourceConfig)
    x: XSourceConfig = Field(default_factory=XSourceConfig)
    linkedin: LinkedInSourceConfig = Field(default_factory=LinkedInSourceConfig)


# ---- 공통 설정 ---------------------------------------------------------------


class RequestConfig(BaseModel):
    delay_seconds: tuple[float, float] = (2.0, 6.0)
    timeout_seconds: float = 30.0
    retries: int = 3
    retry_delay_seconds: float = 5.0
    max_consecutive_failures: int = 3


class MediaConfig(BaseModel):
    download: bool = True
    dir: str = "media"
    types: list[str] = Field(default_factory=lambda: ["image", "gif"])
    max_bytes: int = 10_485_760  # 10MB
    timeout_seconds: float = 20.0


class DigestConfig(BaseModel):
    excerpt_length: int = 200
    top_n_per_topic: int = 10


class Settings(BaseModel):
    timezone: str = "Asia/Seoul"
    lookback_hours: int = 24
    output_dir: str = "output"
    state_db: str = "state/seen.db"
    request: RequestConfig = Field(default_factory=RequestConfig)
    sources: SourcesConfig = Field(default_factory=SourcesConfig)
    media: MediaConfig = Field(default_factory=MediaConfig)
    digest: DigestConfig = Field(default_factory=DigestConfig)

    def resolve(self, path: str) -> Path:
        """상대경로를 프로젝트 루트 기준 절대경로로 변환."""
        p = Path(path)
        return p if p.is_absolute() else PROJECT_ROOT / p


# ---- 인물 ------------------------------------------------------------------

_PLATFORM_FIELDS = ("x", "bluesky", "threads", "rss", "linkedin")


class Person(BaseModel):
    name: str
    x: str | None = None
    bluesky: str | None = None
    threads: str | None = None
    rss: str | None = None  # 피드 URL
    linkedin: str | None = None

    def handle_for(self, platform: str) -> str | None:
        return getattr(self, platform, None)

    def platforms(self) -> list[str]:
        return [p for p in _PLATFORM_FIELDS if self.handle_for(p)]


class PeopleConfig(BaseModel):
    people: list[Person]

    @model_validator(mode="after")
    def _unique_names(self) -> "PeopleConfig":
        seen: set[str] = set()
        for p in self.people:
            if p.name in seen:
                raise ValueError(f"people.yaml에 중복된 이름: {p.name}")
            seen.add(p.name)
        return self


# ---- 주제 ------------------------------------------------------------------


class TopicRule(BaseModel):
    key: str
    label_ko: str
    keywords: list[str]


class TopicsConfig(BaseModel):
    fallback: str = "general"
    fallback_label_ko: str = "일반"
    topics: list[TopicRule]

    def label(self, key: str) -> str:
        if key == self.fallback:
            return self.fallback_label_ko
        for t in self.topics:
            if t.key == key:
                return t.label_ko
        return key

    def order(self) -> list[str]:
        """digest 그룹 순서: 정의된 주제들 + fallback 마지막."""
        return [t.key for t in self.topics] + [self.fallback]


# ---- 로더 ------------------------------------------------------------------


def _read_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_settings(path: Path | str | None = None) -> Settings:
    p = Path(path) if path else CONFIG_DIR / "settings.yaml"
    return Settings.model_validate(_read_yaml(p))


def load_people(path: Path | str | None = None) -> list[Person]:
    p = Path(path) if path else CONFIG_DIR / "people.yaml"
    return PeopleConfig.model_validate(_read_yaml(p)).people


def load_topics(path: Path | str | None = None) -> TopicsConfig:
    p = Path(path) if path else CONFIG_DIR / "topics.yaml"
    return TopicsConfig.model_validate(_read_yaml(p))
