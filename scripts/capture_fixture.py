"""개발용 픽스처 캡처 도구.

브라우저가 필요한 소스(Threads/X)의 실제 페이로드를 한 번 받아 tests/fixtures에
저장해, 파서를 오프라인에서 개발/테스트할 수 있게 한다.

사용:
    uv run python scripts/capture_fixture.py threads choi.openai
    uv run python scripts/capture_fixture.py x karpathy        # cookies/x.json 필요

저장물:
    tests/fixtures/<platform>_<handle>.html         (렌더된 페이지 body)
    tests/fixtures/<platform>_<handle>.xhr.json     (capture_xhr가 잡은 응답들, 있으면)

주의: X HTML에는 세션이 반영될 수 있으니, 커밋 전 민감정보가 없는지 확인할 것.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def _save(platform: str, handle: str) -> None:
    from scrapling.fetchers import DynamicFetcher

    safe = handle.replace(".", "_").replace("@", "")
    if platform == "threads":
        url = f"https://www.threads.com/@{handle}"
        kwargs = dict(headless=True, network_idle=True, timeout=45000)
    elif platform == "x":
        url = f"https://x.com/{handle}"
        cookie_file = Path("cookies/x.json")
        if not cookie_file.exists():
            print("cookies/x.json 이 필요합니다.")
            sys.exit(1)
        from it_news_scraper.cookies import load_cookies_for_browser

        kwargs = dict(
            headless=True, network_idle=True, timeout=60000,
            cookies=load_cookies_for_browser(cookie_file, domain=".x.com"),
            capture_xhr=r"UserTweets|UserByScreenName",
        )
    else:
        print(f"알 수 없는 플랫폼: {platform}")
        sys.exit(1)

    resp = DynamicFetcher.fetch(url, **kwargs)
    page = resp.body if isinstance(resp.body, str) else resp.body.decode("utf-8", "replace")
    FIXTURES.mkdir(parents=True, exist_ok=True)
    html_path = FIXTURES / f"{platform}_{safe}.html"
    html_path.write_text(page, encoding="utf-8")
    print(f"저장 {html_path} ({len(page)} bytes, HTTP {resp.status})")

    captured = getattr(resp, "captured_xhr", None) or []
    if captured:
        payloads = []
        for x in captured:
            try:
                payloads.append(x.json())
            except Exception:  # noqa: BLE001
                pass
        xhr_path = FIXTURES / f"{platform}_{safe}.xhr.json"
        xhr_path.write_text(json.dumps(payloads, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"저장 {xhr_path} ({len(payloads)} XHR 응답)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    _save(sys.argv[1], sys.argv[2])
