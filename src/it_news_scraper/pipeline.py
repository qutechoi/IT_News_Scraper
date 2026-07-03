"""수집 파이프라인 — 소스×인물 순회, 장애 격리, 분류, 미디어, 저장, 출력.

핵심 불변식:
- (소스, 인물) 하나의 실패가 전체 실행을 절대 중단시키지 않는다.
- 한 소스가 연속 max_consecutive_failures회 실패하면 그 실행 동안 포기한다.
- 출력 파일은 항상 DB(get_day)에서 재투영하므로 부분 실패에도 일관적이다.
"""

from __future__ import annotations

import logging
import random
import time
from datetime import datetime, timedelta, timezone

from .classify import TopicClassifier
from .config import Person, Settings, TopicsConfig
from .dedup import Store
from .media import download_post_media
from .models import RunReport, SourceStats
from .output import refresh_latest, write_day
from .sources import build_enabled_sources
from .sources.base import BaseSource, SourceUnavailable
from .textutils import day_local

log = logging.getLogger(__name__)


def _delay(source: BaseSource, settings: Settings) -> tuple[float, float]:
    return tuple(getattr(source.cfg, "delay_seconds", None) or settings.request.delay_seconds)


def _sleep(source: BaseSource, settings: Settings) -> None:
    lo, hi = _delay(source, settings)
    time.sleep(random.uniform(lo, hi))


def collect(
    settings: Settings,
    people: list[Person],
    topics: TopicsConfig,
    *,
    sources_filter: set[str] | None = None,
    people_filter: set[str] | None = None,
    since: datetime | None = None,
    dry_run: bool = False,
) -> RunReport:
    """수집 실행. RunReport를 반환한다."""
    now = datetime.now(timezone.utc)
    since = since or (now - timedelta(hours=settings.lookback_hours))
    report = RunReport(started_at=now)
    classifier = TopicClassifier(topics)

    sources = build_enabled_sources(settings)
    if sources_filter:
        sources = [s for s in sources if s.name in sources_filter]

    targets = [p for p in people if not people_filter or p.name in people_filter]

    store = None if dry_run else Store(settings.resolve(settings.state_db))
    output_dir = settings.resolve(settings.output_dir)
    affected_days: set[str] = set()

    try:
        for source in sources:
            stats = SourceStats(source=source.name)
            try:
                source.check_available()
            except SourceUnavailable as e:
                stats.skipped_reason = str(e)
                log.warning("[%s] 건너뜀 — %s", source.name, e)
                report.stats.append(stats)
                continue

            relevant = [p for p in targets if p.handle_for(source.name)]
            stats.people = len(relevant)
            consecutive = 0

            for person in relevant:
                if consecutive >= settings.request.max_consecutive_failures:
                    msg = f"{person.name} 이후 중단(연속 {consecutive}회 실패)"
                    stats.errors.append(msg)
                    log.warning("[%s] %s", source.name, msg)
                    break
                try:
                    posts = source.fetch_recent(person, since)
                    consecutive = 0
                except Exception as e:  # noqa: BLE001 — 인물 단위 격리
                    consecutive += 1
                    stats.errors.append(f"{person.name}: {e}")
                    log.warning("[%s] %s 실패: %s", source.name, person.name, e)
                    _sleep(source, settings)
                    continue

                stats.fetched += len(posts)
                for post in posts:
                    post.topics = classifier.classify(post.text)
                    if dry_run or store is None:
                        continue
                    day = day_local(post.created_at, settings.timezone)
                    download_post_media(post, day, output_dir, settings.media)
                    result = store.upsert(post, day)
                    if result == "new":
                        stats.new += 1
                    else:
                        stats.updated += 1
                    affected_days.add(day)

                log.info(
                    "[%s] %s: 수집 %d건", source.name, person.name, len(posts),
                )
                _sleep(source, settings)

            report.stats.append(stats)

        if not dry_run and store is not None:
            for day in sorted(affected_days):
                write_day(day, store.get_day(day), settings, topics, now)
            refresh_latest(settings)
            report.affected_days = sorted(affected_days)
            report.total_new = sum(s.new for s in report.stats)
            report.finished_at = datetime.now(timezone.utc)
            store.record_run(report)
        else:
            report.finished_at = datetime.now(timezone.utc)
    finally:
        if store is not None:
            store.close()

    return report


def rebuild_day(settings: Settings, topics: TopicsConfig, day: str) -> int:
    """네트워크 없이 DB에서 해당 날짜의 출력 파일을 재생성. 게시물 수 반환."""
    now = datetime.now(timezone.utc)
    with Store(settings.resolve(settings.state_db)) as store:
        posts = store.get_day(day)
    write_day(day, posts, settings, topics, now)
    refresh_latest(settings)
    return len(posts)


def format_report(report: RunReport, settings: Settings) -> str:
    """실행 요약을 한국어 콘솔 텍스트로."""
    from .textutils import format_kst

    end = report.finished_at or report.started_at
    lines = [f"==== 수집 결과 ({format_kst(end, settings.timezone)} KST) ===="]
    for s in report.stats:
        if s.skipped_reason:
            lines.append(f"[{s.source:<8}] 건너뜀 — {s.skipped_reason}")
            continue
        err = f" | 오류 {len(s.errors)}" if s.errors else " | 오류 0"
        lines.append(
            f"[{s.source:<8}] 대상 {s.people}명 | 수집 {s.fetched}건 | "
            f"신규 {s.new}건 | 갱신 {s.updated}건{err}"
        )
        for e in s.errors:
            lines.append(f"           └ {e}")
    if report.affected_days:
        days = ", ".join(report.affected_days)
        lines.append(f"신규 게시물 {report.total_new}건 → {days} 기록 완료")
    return "\n".join(lines)
