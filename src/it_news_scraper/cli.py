"""it-news CLI — 수집/재생성/목록/점검 명령."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import typer
from dateutil import parser as dtparse

from . import __version__, pipeline
from .config import load_people, load_settings, load_topics
from .textutils import day_local

app = typer.Typer(
    name="it-news",
    help="AI/IT 유명 인사들의 소셜 게시물을 수집·정리해 블로그 앱용 파일로 출력합니다.",
    no_args_is_help=True,
    add_completion=False,
)


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _csv_set(value: str | None) -> set[str] | None:
    if not value:
        return None
    return {v.strip() for v in value.split(",") if v.strip()}


def _parse_since(value: str, tz: str) -> datetime:
    dt = dtparse.parse(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(tz))
    return dt.astimezone(timezone.utc)


@app.command()
def collect(
    sources: str = typer.Option(None, "--sources", help="쉼표 구분 소스 필터 (예: bluesky,rss)"),
    people: str = typer.Option(None, "--people", help="쉼표 구분 인물 이름 필터"),
    since: str = typer.Option(None, "--since", help="수집 시작 시각 (예: 2026-07-03 또는 2026-07-03T00:00)"),
    dry_run: bool = typer.Option(False, "--dry-run", help="수집·분류만 하고 저장/출력하지 않음"),
    verbose: bool = typer.Option(False, "-v", "--verbose", help="상세 로그"),
) -> None:
    """소셜 게시물을 수집해 posts.json/digest.md로 출력."""
    _setup_logging(verbose)
    settings = load_settings()
    since_dt = _parse_since(since, settings.timezone) if since else None
    report = pipeline.collect(
        settings, load_people(), load_topics(),
        sources_filter=_csv_set(sources),
        people_filter=_csv_set(people),
        since=since_dt,
        dry_run=dry_run,
    )
    typer.echo(pipeline.format_report(report, settings))
    if dry_run:
        typer.echo("(dry-run: 저장/출력 안 함)")

    def _succeeded(s) -> bool:
        return s.skipped_reason is None and (s.fetched > 0 or s.people == 0)

    if report.stats and not any(_succeeded(s) for s in report.stats):
        raise typer.Exit(2)


@app.command(name="rebuild-digest")
def rebuild_digest(
    date: str = typer.Option(None, "--date", help="YYYY-MM-DD (기본: 오늘 KST)"),
) -> None:
    """DB에서 해당 날짜의 출력 파일을 네트워크 없이 재생성."""
    _setup_logging(False)
    settings = load_settings()
    topics = load_topics()
    day = date or day_local(datetime.now(timezone.utc), settings.timezone)
    n = pipeline.rebuild_day(settings, topics, day)
    typer.echo(f"{day}: {n}건 재생성 완료")


@app.command(name="list-people")
def list_people() -> None:
    """수집 대상 인물과 플랫폼별 핸들 출력."""
    people = load_people()
    typer.echo(f"총 {len(people)}명")
    for p in people:
        handles = ", ".join(f"{pl}={p.handle_for(pl)}" for pl in p.platforms())
        typer.echo(f"  {p.name}: {handles or '(핸들 없음)'}")


@app.command()
def check() -> None:
    """설정·쿠키·DB·의존성을 점검 (cron 디버깅용)."""
    _setup_logging(False)
    ok = True

    try:
        settings = load_settings()
        people = load_people()
        load_topics()
        typer.echo(f"[OK] 설정 로드: 인물 {len(people)}명")
    except Exception as e:  # noqa: BLE001
        typer.echo(f"[에러] 설정 로드 실패: {e}")
        raise typer.Exit(1)

    try:
        from scrapling.fetchers import DynamicFetcher, Fetcher, StealthyFetcher  # noqa: F401
        typer.echo("[OK] scrapling import")
    except Exception as e:  # noqa: BLE001
        typer.echo(f"[에러] scrapling import 실패: {e}")
        ok = False

    try:
        db_path = settings.resolve(settings.state_db)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        from .dedup import Store
        Store(db_path).close()
        typer.echo(f"[OK] DB 쓰기 가능: {db_path}")
    except Exception as e:  # noqa: BLE001
        typer.echo(f"[에러] DB 접근 실패: {e}")
        ok = False

    # 쿠키 파일은 없어도 경고만 (해당 소스만 건너뜀)
    for name, cfg in (("x", settings.sources.x), ("linkedin", settings.sources.linkedin)):
        if not getattr(cfg, "enabled", False):
            continue
        cookie_path = settings.resolve(cfg.cookie_file)
        if cookie_path.exists():
            typer.echo(f"[OK] {name} 쿠키: {cookie_path}")
        else:
            typer.echo(f"[경고] {name} 쿠키 없음: {cookie_path} — 해당 소스는 건너뜁니다")

    raise typer.Exit(0 if ok else 1)


@app.command()
def version() -> None:
    """버전 출력."""
    typer.echo(f"it-news {__version__}")


if __name__ == "__main__":
    app()
