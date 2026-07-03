"""SQLite 상태 저장소 — 수집된 게시물의 진실의 원천.

출력 파일(posts.json/digest.md)은 이 DB의 투영이므로, 같은 날짜를 언제든
재빌드해도 동일 결과가 나온다(멱등). 신규/갱신 구분으로 '오늘 처음 본' 게시물만
신규로 집계하고, 기존 게시물은 인게이지먼트 수치만 갱신한다.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Literal

from .models import Post, RunReport

_SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
  id            TEXT PRIMARY KEY,
  platform      TEXT NOT NULL,
  native_id     TEXT NOT NULL,
  author_handle TEXT,
  created_at    TEXT NOT NULL,
  day_local     TEXT NOT NULL,
  first_seen_at TEXT NOT NULL,
  json          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_posts_day ON posts(day_local);
CREATE TABLE IF NOT EXISTS runs (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at   TEXT,
  finished_at  TEXT,
  summary_json TEXT
);
"""

UpsertResult = Literal["new", "updated"]


class Store:
    """게시물 상태 SQLite 저장소 (컨텍스트 매니저)."""

    def __init__(self, db_path: Path | str) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        self.conn.close()

    def upsert(self, post: Post, day_local: str) -> UpsertResult:
        """신규면 INSERT('new'), 기존이면 json/수치만 UPDATE('updated').

        first_seen_at은 최초 삽입 시각으로 고정 유지한다.
        """
        payload = post.model_dump_json()
        created = post.created_at.isoformat()
        row = self.conn.execute("SELECT 1 FROM posts WHERE id=?", (post.id,)).fetchone()
        if row is None:
            self.conn.execute(
                "INSERT INTO posts(id, platform, native_id, author_handle, "
                "created_at, day_local, first_seen_at, json) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (
                    post.id, post.platform, post.native_id, post.author.handle,
                    created, day_local, post.collected_at.isoformat(), payload,
                ),
            )
            self.conn.commit()
            return "new"
        self.conn.execute(
            "UPDATE posts SET json=?, created_at=?, day_local=?, author_handle=? WHERE id=?",
            (payload, created, day_local, post.author.handle, post.id),
        )
        self.conn.commit()
        return "updated"

    def get_day(self, day_local: str) -> list[Post]:
        """해당 KST 날짜에 속한 모든 게시물을 Post로 복원해 반환."""
        rows = self.conn.execute(
            "SELECT json FROM posts WHERE day_local=? ORDER BY created_at DESC",
            (day_local,),
        ).fetchall()
        return [Post.model_validate_json(r["json"]) for r in rows]

    def days(self) -> list[str]:
        """저장된 모든 day_local(오름차순)."""
        rows = self.conn.execute(
            "SELECT DISTINCT day_local FROM posts ORDER BY day_local"
        ).fetchall()
        return [r["day_local"] for r in rows]

    def has(self, post_id: str) -> bool:
        return self.conn.execute(
            "SELECT 1 FROM posts WHERE id=?", (post_id,)
        ).fetchone() is not None

    def record_run(self, report: RunReport) -> None:
        self.conn.execute(
            "INSERT INTO runs(started_at, finished_at, summary_json) VALUES(?,?,?)",
            (
                report.started_at.isoformat(),
                report.finished_at.isoformat() if report.finished_at else None,
                report.model_dump_json(),
            ),
        )
        self.conn.commit()
