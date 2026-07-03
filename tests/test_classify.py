"""classify.py 테스트 — 단어경계·멀티라벨·한글·prefix."""

from __future__ import annotations

import pytest

from it_news_scraper.classify import TopicClassifier
from it_news_scraper.config import load_topics


@pytest.fixture(scope="module")
def clf() -> TopicClassifier:
    return TopicClassifier(load_topics())


def test_english_word_boundary_no_false_match(clf):
    # 'ai'가 'said', 'aid'에 오매치되면 안 됨
    assert clf.classify("She said aid arrived") == ["general"]


def test_openai_matches_ai_llm(clf):
    assert "ai_llm" in clf.classify("OpenAI released a new model")


def test_korean_substring(clf):
    assert "ai_llm" in clf.classify("새로운 인공지능 에이전트를 공개했다")


def test_multilabel(clf):
    topics = clf.classify("NVIDIA GPU로 LLM 추론을 가속한다")
    assert "semiconductor" in topics
    assert "ai_llm" in topics


def test_prefix_match_plural(clf):
    # 긴 단일어는 prefix 매칭 → 'agents', 'papers'
    assert "ai_llm" in clf.classify("autonomous agents everywhere")
    assert "research" in clf.classify("two new papers on arxiv")


def test_fallback(clf):
    assert clf.classify("good morning everyone") == ["general"]


def test_empty_text_fallback(clf):
    assert clf.classify("") == ["general"]


def test_order_follows_rules(clf):
    # 정의 순서: ai_llm이 semiconductor보다 앞
    topics = clf.classify("semiconductor and llm")
    assert topics.index("ai_llm") < topics.index("semiconductor")
