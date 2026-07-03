"""cookies.py 테스트 — 두 포맷 파싱·정규화."""

from __future__ import annotations

import json

from it_news_scraper.cookies import (
    cookie_expiry,
    load_cookies_for_browser,
    load_cookies_for_http,
)


def _write(tmp_path, name, data):
    p = tmp_path / name
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


def test_minimal_dict_format(tmp_path):
    p = _write(tmp_path, "x.json", {"auth_token": "AT", "ct0": "CT"})
    browser = load_cookies_for_browser(p, domain=".x.com")
    assert {c["name"] for c in browser} == {"auth_token", "ct0"}
    assert all(c["domain"] == ".x.com" and c["path"] == "/" for c in browser)
    http = load_cookies_for_http(p)
    assert http == {"auth_token": "AT", "ct0": "CT"}


def test_cookie_editor_list_format(tmp_path):
    data = [
        {
            "name": "auth_token", "value": "AT", "domain": ".x.com", "path": "/",
            "expirationDate": 9999999999, "httpOnly": True, "secure": True,
            "sameSite": "no_restriction",
        },
        {"name": "ct0", "value": "CT", "domain": ".x.com", "sameSite": "lax"},
    ]
    p = _write(tmp_path, "x.json", data)
    browser = load_cookies_for_browser(p)
    auth = next(c for c in browser if c["name"] == "auth_token")
    assert auth["sameSite"] == "None"       # no_restriction 정규화
    assert auth["secure"] is True
    assert auth["expires"] == 9999999999.0
    ct0 = next(c for c in browser if c["name"] == "ct0")
    assert ct0["sameSite"] == "Lax"
    assert load_cookies_for_http(p) == {"auth_token": "AT", "ct0": "CT"}


def test_cookie_expiry(tmp_path):
    data = [{"name": "auth_token", "value": "AT", "expirationDate": 1893456000}]  # 2030-01-01
    p = _write(tmp_path, "x.json", data)
    exp = cookie_expiry(p)
    assert exp is not None
    assert exp.year == 2030


def test_expiry_none_for_minimal(tmp_path):
    p = _write(tmp_path, "x.json", {"auth_token": "AT"})
    assert cookie_expiry(p) is None
