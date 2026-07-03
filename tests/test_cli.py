"""cli.py 스모크 테스트 (네트워크 없음)."""

from __future__ import annotations

from typer.testing import CliRunner

from it_news_scraper.cli import app

runner = CliRunner()


def test_version():
    r = runner.invoke(app, ["version"])
    assert r.exit_code == 0
    assert "it-news" in r.output


def test_help():
    r = runner.invoke(app, ["--help"])
    assert r.exit_code == 0
    assert "collect" in r.output
    assert "rebuild-digest" in r.output


def test_list_people():
    r = runner.invoke(app, ["list-people"])
    assert r.exit_code == 0
    assert "Simon Willison" in r.output
    assert "CHOI" in r.output
    assert "choi.openai" in r.output


def test_check():
    r = runner.invoke(app, ["check"])
    assert r.exit_code == 0
    assert "설정 로드" in r.output
    assert "scrapling import" in r.output
