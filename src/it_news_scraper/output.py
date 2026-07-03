"""출력 작성 — posts.json / digest.md / latest.json (모두 원자적 write).

출력 파일은 DB의 투영이므로, 같은 날짜에 대해 write_day를 몇 번 호출해도
동일 결과가 나온다. 이미지는 로컬 경로가 있으면 임베드하고, 없으면 원본 URL을
쓰되 어느 경우든 출처 캡션을 붙여 크레딧 없는 사용을 방지한다.
"""

from __future__ import annotations

import json
import re
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path

from .config import Settings, TopicsConfig
from .models import Post
from .ranking import rank
from .textutils import excerpt, format_kst

SCHEMA_VERSION = 1
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_PLATFORM_LABEL = {
    "x": "X",
    "threads": "Threads",
    "bluesky": "Bluesky",
    "rss": "블로그",
    "linkedin": "LinkedIn",
}


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def _sorted_posts(posts: list[Post]) -> list[Post]:
    return sorted(posts, key=lambda p: p.created_at, reverse=True)


def build_posts_json(day: str, posts: list[Post], settings: Settings, now: datetime) -> dict:
    ordered = _sorted_posts(posts)
    counts = Counter(p.platform for p in ordered)
    return {
        "schema_version": SCHEMA_VERSION,
        "date": day,
        "date_timezone": settings.timezone,
        "generated_at": now.astimezone().isoformat(),
        "post_count": len(ordered),
        "source_counts": dict(counts),
        "posts": [p.model_dump(mode="json") for p in ordered],
    }


def _reactions_line(post: Post) -> str | None:
    m = post.metrics
    parts: list[str] = []
    if m.likes is not None:
        parts.append(f"좋아요 {m.likes:,}")
    if m.reposts is not None:
        parts.append(f"리포스트 {m.reposts:,}")
    if m.replies is not None:
        parts.append(f"댓글 {m.replies:,}")
    if m.views is not None:
        parts.append(f"조회 {m.views:,}")
    return " · ".join(parts) if parts else None


def _digest_rel_media(local_path: str, day: str) -> str:
    """output 루트 기준 local_path를 digest.md(날짜 폴더 내) 기준 상대경로로 변환."""
    prefix = f"{day}/"
    return local_path[len(prefix):] if local_path.startswith(prefix) else local_path


def _render_post(post: Post, settings: Settings) -> list[str]:
    tz = settings.timezone
    handle = post.author.handle
    label = _PLATFORM_LABEL.get(post.platform, post.platform)
    lines = [f"### {post.author.name} (@{handle}) — {label}", ""]
    lines.append(f"- 시각: {format_kst(post.created_at, tz)} KST")
    reactions = _reactions_line(post)
    if reactions:
        lines.append(f"- 반응: {reactions}")
    body = excerpt(post.text, settings.digest.excerpt_length)
    if body:
        lines.append(f"- {body}")
    if post.url:
        lines.append(f"- 원문: {post.url}")

    for m in post.media:
        src = _digest_rel_media(m.local_path, format_kst(post.created_at, tz)[:10]) \
            if m.local_path else m.url
        alt = m.alt_text or f"{post.author.name} {label} 이미지"
        if m.type in ("image", "gif"):
            lines.append("")
            lines.append(f"![{alt}]({src})")
        c = m.credit
        lines.append(
            f"> 이미지 출처: {c.author_name}(@{c.author_handle}) · "
            f"{_PLATFORM_LABEL.get(c.platform, c.platform)} · {c.source_post_url}"
        )
    lines.append("")
    return lines


def build_digest_md(
    day: str, posts: list[Post], settings: Settings, topics: TopicsConfig, now: datetime,
) -> str:
    tz = settings.timezone
    # 대표 주제(topics[0])로 그룹화 — 멀티라벨 게시물은 첫 주제에만 노출
    groups: dict[str, list[Post]] = {key: [] for key in topics.order()}
    for post in posts:
        primary = post.topics[0] if post.topics else topics.fallback
        if primary not in groups:
            primary = topics.fallback
        groups[primary].append(post)

    counts = Counter(p.platform for p in posts)
    breakdown = " · ".join(
        f"{_PLATFORM_LABEL.get(k, k)} {v}" for k, v in counts.items()
    )
    day_dt = datetime.fromisoformat(day)

    out: list[str] = [
        f"# AI/IT 소식 다이제스트 — {day} ({'월화수목금토일'[day_dt.weekday()]})",
        "",
        f"> 생성: {format_kst(now, tz)} KST | 총 {len(posts)}건"
        + (f" | {breakdown}" if breakdown else ""),
        "",
    ]

    top_n = settings.digest.top_n_per_topic
    for key in topics.order():
        group = groups[key]
        if not group:
            continue
        ranked = rank(group)[:top_n]
        out.append(f"## {topics.label(key)} ({len(group)}건)")
        out.append("")
        for post in ranked:
            out.extend(_render_post(post, settings))
    return "\n".join(out).rstrip() + "\n"


def write_day(
    day: str,
    posts: list[Post],
    settings: Settings,
    topics: TopicsConfig,
    now: datetime,
) -> None:
    """해당 날짜의 posts.json + digest.md를 원자적으로 기록."""
    output_dir = settings.resolve(settings.output_dir)
    day_dir = output_dir / day
    posts_json = build_posts_json(day, posts, settings, now)
    _atomic_write_text(
        day_dir / "posts.json",
        json.dumps(posts_json, ensure_ascii=False, indent=2),
    )
    _atomic_write_text(day_dir / "digest.md", build_digest_md(day, posts, settings, topics, now))


def refresh_latest(settings: Settings) -> str | None:
    """가장 최신 날짜 폴더의 posts.json을 output/latest.json으로 복사."""
    output_dir = settings.resolve(settings.output_dir)
    if not output_dir.exists():
        return None
    days = sorted(
        d.name for d in output_dir.iterdir() if d.is_dir() and _DATE_RE.match(d.name)
    )
    if not days:
        return None
    latest_src = output_dir / days[-1] / "posts.json"
    if not latest_src.exists():
        return None
    tmp = output_dir / "latest.json.tmp"
    shutil.copyfile(latest_src, tmp)
    tmp.replace(output_dir / "latest.json")
    return days[-1]
