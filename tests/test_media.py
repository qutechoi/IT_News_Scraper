"""media.py 테스트 — 다운로드·출처유지·소프트실패·멱등 (오프라인 가짜 fetch)."""

from __future__ import annotations

from datetime import datetime, timezone

from it_news_scraper.config import MediaConfig
from it_news_scraper.media import FetchResult, download_post_media
from it_news_scraper.models import Author, Credit, Media, Post

DT = datetime(2026, 7, 4, 12, 0, tzinfo=timezone.utc)


def _post(url="https://cdn.example/abc", mtype="image", pid="abcd1234ef567890") -> Post:
    credit = Credit(
        author_name="CHOI", author_handle="choi.openai",
        platform="threads", source_post_url="https://threads.net/@choi.openai/post/1",
    )
    return Post(
        id=pid, platform="threads", native_id="1",
        author=Author(name="CHOI", handle="choi.openai", profile_url="u"),
        url="u", text="t", created_at=DT, collected_at=DT,
        media=[Media(type=mtype, url=url, credit=credit)],
    )


def test_download_success(tmp_path):
    post = _post()
    fetch = lambda url: FetchResult(200, "image/png", b"\x89PNGdata")  # noqa: E731
    download_post_media(post, "2026-07-04", tmp_path, MediaConfig(), fetch=fetch)
    m = post.media[0]
    assert m.local_path == "2026-07-04/media/abcd1234ef567890_0.png"
    saved = tmp_path / "2026-07-04" / "media" / "abcd1234ef567890_0.png"
    assert saved.read_bytes() == b"\x89PNGdata"
    assert m.credit.author_handle == "choi.openai"  # 출처 유지


def test_failure_is_soft_keeps_credit(tmp_path):
    post = _post()
    fetch = lambda url: FetchResult(500, None, b"")  # noqa: E731
    download_post_media(post, "2026-07-04", tmp_path, MediaConfig(), fetch=fetch)
    assert post.media[0].local_path is None
    assert post.media[0].credit.source_post_url  # 출처는 남음
    assert post.media[0].url  # 원본 참조 가능


def test_size_limit_skips(tmp_path):
    post = _post()
    fetch = lambda url: FetchResult(200, "image/png", b"x" * 100)  # noqa: E731
    download_post_media(post, "2026-07-04", tmp_path, MediaConfig(max_bytes=10), fetch=fetch)
    assert post.media[0].local_path is None


def test_video_type_not_downloaded(tmp_path):
    post = _post(mtype="video")
    calls: list[str] = []

    def fetch(url):
        calls.append(url)
        return FetchResult(200, "video/mp4", b"x")

    download_post_media(post, "2026-07-04", tmp_path, MediaConfig(), fetch=fetch)
    assert post.media[0].local_path is None
    assert calls == []  # types=[image,gif]이라 video는 fetch조차 안 함


def test_idempotent_no_redownload(tmp_path):
    calls: list[str] = []

    def fetch(url):
        calls.append(url)
        return FetchResult(200, "image/jpeg", b"jpegdata")

    download_post_media(_post(), "2026-07-04", tmp_path, MediaConfig(), fetch=fetch)
    post2 = _post()  # 새 객체(local_path None)지만 파일은 이미 존재
    download_post_media(post2, "2026-07-04", tmp_path, MediaConfig(), fetch=fetch)
    assert len(calls) == 1  # 재다운로드 없음
    assert post2.media[0].local_path == "2026-07-04/media/abcd1234ef567890_0.jpg"


def test_ext_from_bluesky_cdn_no_suffix(tmp_path):
    # Bluesky CDN URL은 확장자가 없음 → content-type으로 결정
    post = _post(url="https://cdn.bsky.app/img/feed_fullsize/plain/did:plc:x/bafkrei")
    fetch = lambda url: FetchResult(200, "image/jpeg; charset=binary", b"data")  # noqa: E731
    download_post_media(post, "2026-07-04", tmp_path, MediaConfig(), fetch=fetch)
    assert post.media[0].local_path.endswith(".jpg")
