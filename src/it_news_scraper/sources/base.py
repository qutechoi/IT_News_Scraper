"""소스 플러그인 기반 클래스 및 예외."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import ClassVar

from ..config import RequestConfig
from ..models import Post


class SourceUnavailable(Exception):
    """가용성 전제조건 불충족(쿠키 없음/만료 등). 한국어 사유 메시지를 담는다."""


class BaseSource(ABC):
    """플랫폼 소스의 추상 기반.

    각 구현체는 순수 파싱 함수를 fetch와 분리해 픽스처로 오프라인 테스트한다.
    """

    name: ClassVar[str]
    requires_cookies: ClassVar[bool] = False

    def __init__(self, cfg, request_cfg: RequestConfig) -> None:
        self.cfg = cfg
        self.req = request_cfg

    def check_available(self) -> None:
        """전제조건 미충족 시 SourceUnavailable을 raise. 기본은 no-op."""

    @abstractmethod
    def fetch_recent(self, person, since: datetime) -> list[Post]:
        """한 인물의 최신 게시물(created_at >= since)을 정규화해 반환.

        '게시물 없음'은 빈 리스트로, 실제 오류는 예외로 표현한다.
        """
        raise NotImplementedError
