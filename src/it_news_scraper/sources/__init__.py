"""소스 플러그인 레지스트리.

Phase 진행에 따라 threads/x/linkedin이 추가된다.
"""

from __future__ import annotations

from ..config import Settings
from .base import BaseSource, SourceUnavailable
from .bluesky import BlueskySource
from .rss import RssSource
from .linkedin import LinkedInSource
from .threads import ThreadsSource
from .x_twitter import XSource

SOURCE_REGISTRY: dict[str, type[BaseSource]] = {
    "bluesky": BlueskySource,
    "rss": RssSource,
    "threads": ThreadsSource,
    "x": XSource,
    "linkedin": LinkedInSource,
}


def build_enabled_sources(settings: Settings) -> list[BaseSource]:
    """settings에서 enabled인 소스들을 인스턴스화해 반환."""
    out: list[BaseSource] = []
    for name, cls in SOURCE_REGISTRY.items():
        cfg = getattr(settings.sources, name)
        if getattr(cfg, "enabled", False):
            out.append(cls(cfg, settings.request))
    return out


__all__ = ["SOURCE_REGISTRY", "build_enabled_sources", "BaseSource", "SourceUnavailable"]
