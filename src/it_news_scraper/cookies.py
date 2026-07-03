"""쿠키 로딩 — Cookie-Editor JSON 및 최소 dict 두 포맷 지원.

브라우저 소스(DynamicFetcher)용 SetCookieParam 리스트 또는 HTTP Fetcher용
{name: value} dict로 변환한다. cookies/README.md에 내보내기 방법을 안내한다.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

_SAMESITE = {"no_restriction": "None", "lax": "Lax", "strict": "Strict"}


def _load_raw(path: Path) -> list | dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _normalize_samesite(value: str | None) -> str:
    return _SAMESITE.get((value or "").lower(), "Lax")


def load_cookies_for_browser(path: Path | str, domain: str = ".x.com") -> list[dict]:
    """Playwright SetCookieParam 리스트로 변환.

    - 최소 dict({auth_token, ct0})는 domain/path를 채워 확장.
    - Cookie-Editor 리스트는 expirationDate→expires, sameSite 정규화.
    """
    data = _load_raw(path)
    now = time.time()
    out: list[dict] = []

    if isinstance(data, dict):
        for name, value in data.items():
            out.append({
                "name": name, "value": str(value),
                "domain": domain, "path": "/",
                "secure": True, "sameSite": "Lax",
            })
        return out

    for c in data:
        name = c.get("name")
        if not name or "value" not in c:
            continue
        cookie = {
            "name": name,
            "value": str(c["value"]),
            "domain": c.get("domain") or domain,
            "path": c.get("path") or "/",
            "httpOnly": bool(c.get("httpOnly", False)),
            "secure": bool(c.get("secure", True)),
            "sameSite": _normalize_samesite(c.get("sameSite")),
        }
        exp = c.get("expirationDate") or c.get("expires")
        if exp and float(exp) > 0:
            cookie["expires"] = float(exp)
            if float(exp) < now:
                log.warning("쿠키 '%s' 이(가) 만료되었습니다.", name)
        # sameSite=None이면 Playwright는 secure=True를 요구
        if cookie["sameSite"] == "None":
            cookie["secure"] = True
        out.append(cookie)
    return out


def load_cookies_for_http(path: Path | str) -> dict[str, str]:
    """HTTP Fetcher용 {name: value} dict."""
    data = _load_raw(path)
    if isinstance(data, dict):
        return {k: str(v) for k, v in data.items()}
    return {c["name"]: str(c["value"]) for c in data if c.get("name") and "value" in c}


def cookie_expiry(path: Path | str, name: str = "auth_token") -> datetime | None:
    """지정 쿠키의 만료 시각(UTC). 없으면 None."""
    data = _load_raw(path)
    if isinstance(data, dict):
        return None
    for c in data:
        if c.get("name") == name:
            exp = c.get("expirationDate") or c.get("expires")
            if exp and float(exp) > 0:
                return datetime.fromtimestamp(float(exp), tz=timezone.utc)
    return None
