"""인게이지먼트 점수 및 정렬.

점수 = likes + 2*reposts + replies (None은 0으로 취급).
좋아요/리포스트/댓글이 모두 None인 게시물(예: RSS)은 점수 None →
주제 그룹 내에서 점수가 있는 게시물보다 뒤, 그들끼리는 최신순.
"""

from __future__ import annotations

from .models import Metrics, Post


def engagement_score(metrics: Metrics) -> int | None:
    if metrics.likes is None and metrics.reposts is None and metrics.replies is None:
        return None
    return (metrics.likes or 0) + 2 * (metrics.reposts or 0) + (metrics.replies or 0)


def sort_key(post: Post) -> tuple[bool, int, float]:
    """정렬 키: (점수없음, -점수, -생성시각) — sorted() 오름차순에 사용."""
    score = engagement_score(post.metrics)
    return (score is None, -(score or 0), -post.created_at.timestamp())


def rank(posts: list[Post]) -> list[Post]:
    """인게이지먼트 내림차순(점수 없는 것은 최신순으로 뒤)으로 정렬한 새 리스트."""
    return sorted(posts, key=sort_key)
