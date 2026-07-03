# IT News Scraper

AI·IT 분야 유명 인사들이 **X · Threads · Bluesky · LinkedIn · RSS**에 올리는 최신 글을
수집하고, 통일된 형식으로 정리해 **날짜별 JSON + 한국어 Markdown 다이제스트**로
저장하는 CLI 앱입니다. 첨부 이미지는 **출처(credit)와 함께** 내려받습니다.
이 출력 파일은 별도의 블로그 포스팅 앱이 읽어가 심층 분석·글쓰기에 사용합니다.

> 프로젝트 전체를 쉬운 말로 풀어 쓴 설명은 **[FOR_Qute.md](./FOR_Qute.md)**,
> 한눈에 보는 사용법은 **[Guide.pdf](./Guide.pdf)** 를 참고하세요.

## 설치

```bash
uv sync --group dev          # 의존성 설치
uv run scrapling install     # 브라우저 바이너리 (Threads/X 수집에 필요)
uv run it-news check         # 설정·DB·의존성 점검
```

## 사용법

```bash
# 활성화된 모든 소스에서 수집
uv run it-news collect

# 소스/인물 제한, 수집 범위 지정
uv run it-news collect --sources bluesky,rss --people "Simon Willison,Ethan Mollick"
uv run it-news collect --since 2026-07-01

# 저장 없이 미리보기
uv run it-news collect --sources bluesky --dry-run -v

# DB에서 특정 날짜 다이제스트만 재생성 (네트워크 없음)
uv run it-news rebuild-digest --date 2026-07-04

# 대상 인물 목록
uv run it-news list-people
```

## 출력

```
output/
├── 2026-07-04/
│   ├── posts.json      # 정규화된 전체 게시물 (블로그 앱이 읽는 계약)
│   ├── digest.md       # 주제별·인기순 한국어 다이제스트
│   └── media/          # 다운로드된 이미지 (출처는 posts.json에 기록)
└── latest.json         # 최신 날짜 posts.json 복사본 (블로그 앱 진입점)
```

블로그 앱은 **`output/latest.json`** 하나만 읽으면 됩니다.

## 플랫폼별 수집 방식

| 플랫폼 | 인증 | 방식 |
|---|---|---|
| **Bluesky** | 불필요 | 공개 AT Protocol API |
| **RSS** | 불필요 | 개인 블로그 피드 (feedparser) |
| **Threads** | 불필요 | 공개 프로필 렌더 + 임베드 JSON 파싱 |
| **X** | **쿠키 필요** | 세션 쿠키로 렌더 + UserTweets GraphQL 캡처 |
| **LinkedIn** | 쿠키 필요 | best-effort, **기본 비활성화** (약관 위험) |

X/LinkedIn 쿠키 설정은 [`cookies/README.md`](./cookies/README.md)를 참고하세요.

## 설정

- `config/settings.yaml` — 활성 소스, 수집 범위, 미디어, 지연 시간
- `config/people.yaml` — 대상 인물과 플랫폼별 핸들
- `config/topics.yaml` — 주제 분류 키워드 (한/영)

## 자동 실행

launchd/cron 설정은 [`docs/scheduling.md`](./docs/scheduling.md)를 참고하세요.

## 개발

```bash
uv run pytest                # 오프라인 테스트 (네트워크 불필요)
uv run ruff check src tests  # 린트
```

## 미디어 저작권 주의

수집한 이미지는 타인의 저작물입니다. 각 이미지에는 작성자·플랫폼·원본 게시물
URL이 `credit`으로 기록됩니다. 개인적 이용·출처 표기를 전제로 하며, 상업적
재배포 여부에 대한 판단과 책임은 이 데이터를 사용하는 다운스트림 앱에 있습니다.
