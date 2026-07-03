"""미디어 다운로드 — 첨부 이미지/GIF를 로컬 저장하고 출처(credit)를 유지.

핵심 원칙: credit은 소스 파서가 이미 채워 두므로, 다운로드가 성공하든 실패하든
출처 정보는 항상 남는다. 다운로드 실패는 소프트(local_path=None, url 유지)로 처리해
게시물 수집 자체를 막지 않는다. 파일이 이미 있으면 재다운로드하지 않는다(멱등).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from .config import MediaConfig
from .models import Post

log = logging.getLogger(__name__)

_CT_EXT = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/avif": ".avif",
}
_URL_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif"}


@dataclass
class FetchResult:
    status: int
    content_type: str | None
    body: bytes


def _default_fetch(url: str, timeout: float) -> FetchResult:
    from scrapling.fetchers import Fetcher

    r = Fetcher.get(url, timeout=timeout, retries=2, stealthy_headers=True)
    ct = r.headers.get("content-type") if getattr(r, "headers", None) else None
    body = r.body if isinstance(r.body, bytes) else str(r.body).encode("utf-8")
    return FetchResult(r.status, ct, body)


def _ext(content_type: str | None, url: str) -> str:
    ct = (content_type or "").split(";")[0].strip().lower()
    if ct in _CT_EXT:
        return _CT_EXT[ct]
    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix in _URL_EXTS:
        return ".jpg" if suffix == ".jpeg" else suffix
    return ".jpg"  # 기본값


def download_post_media(
    post: Post,
    day: str,
    output_dir: Path,
    cfg: MediaConfig,
    *,
    fetch=None,
) -> None:
    """post.media 중 설정된 타입을 다운로드하고 local_path를 채운다(in-place).

    local_path는 output 루트 기준 상대경로(예: '2026-07-04/media/<id>_0.jpg')로
    기록해 latest.json에서도 해석 가능하게 한다.
    """
    if not cfg.download or not post.media:
        return
    if fetch is None:
        fetch = lambda url: _default_fetch(url, cfg.timeout_seconds)  # noqa: E731

    media_dir = output_dir / day / cfg.dir
    for idx, m in enumerate(post.media):
        if m.type not in cfg.types:
            continue
        # 멱등: 이미 받은 파일이 있으면 재다운로드하지 않음
        existing = list(media_dir.glob(f"{post.id}_{idx}.*")) if media_dir.exists() else []
        if existing:
            m.local_path = f"{day}/{cfg.dir}/{existing[0].name}"
            continue
        try:
            res = fetch(m.url)
        except Exception as e:  # noqa: BLE001 — 다운로드 실패는 소프트
            log.warning("미디어 다운로드 실패 %s: %s", m.url, e)
            continue
        if res.status != 200:
            log.warning("미디어 HTTP %s: %s", res.status, m.url)
            continue
        if len(res.body) > cfg.max_bytes:
            log.warning("미디어 크기 초과(%d bytes) 스킵: %s", len(res.body), m.url)
            continue

        ext = _ext(res.content_type, m.url)
        filename = f"{post.id}_{idx}{ext}"
        media_dir.mkdir(parents=True, exist_ok=True)
        path = media_dir / filename
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(res.body)
        tmp.replace(path)
        m.local_path = f"{day}/{cfg.dir}/{filename}"
