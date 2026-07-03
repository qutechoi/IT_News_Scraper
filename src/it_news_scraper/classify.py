"""키워드 기반 주제 분류 (멀티라벨).

매칭 규칙:
- 한글 등 비-ASCII 키워드: 부분문자열 매칭(단어경계 개념이 없음).
- ASCII 짧은 키워드(≤3자)나 여러 단어 구: 앞뒤 단어경계로 엄격 매칭
  (예: 'ai'가 'said'에 오매치되지 않음).
- ASCII 긴 단일 키워드(≥4자): 앞 단어경계 + prefix 매칭으로 활용형 포착
  (예: 'agent' → 'agents'/'agentic', 'paper' → 'papers').
"""

from __future__ import annotations

import re

from .config import TopicsConfig


def _is_ascii(s: str) -> bool:
    return all(ord(c) < 128 for c in s)


def _keyword_pattern(keyword: str) -> str:
    kw = keyword.strip().lower()
    esc = re.escape(kw)
    if not _is_ascii(kw):
        return esc  # CJK: 부분문자열
    lead = r"\b" if kw[:1].isalnum() else ""
    # 여러 단어 구나 짧은 키워드는 뒤 경계로 엄격 매칭, 긴 단일어는 prefix 허용
    strict_tail = (" " in kw) or (len(kw) <= 3)
    trail = (r"\b" if kw[-1:].isalnum() else "") if strict_tail else ""
    return f"{lead}{esc}{trail}"


def _compile_topic(keywords: list[str]) -> re.Pattern[str]:
    alternation = "|".join(_keyword_pattern(k) for k in keywords)
    return re.compile(alternation, re.IGNORECASE)


class TopicClassifier:
    """주제 규칙을 컴파일해 텍스트를 멀티라벨 분류한다."""

    def __init__(self, rules: TopicsConfig) -> None:
        self.rules = rules
        self._patterns: dict[str, re.Pattern[str]] = {
            t.key: _compile_topic(t.keywords) for t in rules.topics
        }

    def classify(self, text: str) -> list[str]:
        """매칭된 주제 키들을 rules 정의 순서로 반환. 없으면 [fallback]."""
        if not text:
            return [self.rules.fallback]
        hits = [key for key, pat in self._patterns.items() if pat.search(text)]
        return hits or [self.rules.fallback]
