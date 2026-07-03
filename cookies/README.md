# 쿠키 설정 안내

X(트위터)와 LinkedIn은 로그인된 세션이 있어야 게시물을 조회할 수 있습니다.
본인(또는 보조) 계정의 쿠키를 내보내 이 폴더에 저장하세요.

> **보안**: 이 폴더의 `*.json`은 `.gitignore`로 커밋되지 않습니다. 쿠키는 계정
> 접근 권한과 같으므로 절대 공유하지 마세요. 저장 후 `chmod 600 cookies/x.json`
> 권장. 계정 잠금 위험을 줄이려면 **보조 계정** 사용을 권장합니다.

## 방법 A — Cookie-Editor 확장 프로그램 (권장)

1. 브라우저에 [Cookie-Editor](https://cookie-editor.com/) 확장 설치
2. `x.com`에 로그인한 상태에서 확장 아이콘 클릭
3. 우측 하단 **Export → Export as JSON** (클립보드에 복사됨)
4. 복사된 내용을 `cookies/x.json` 파일로 저장

LinkedIn도 동일하게 `linkedin.com` 로그인 후 `cookies/linkedin.json`으로 저장.

## 방법 B — DevTools에서 최소 쿠키만 (X)

X는 `auth_token`과 `ct0` 두 개만 있어도 동작합니다.

1. `x.com` 로그인 → F12(개발자 도구) → **Application → Cookies → https://x.com**
2. `auth_token`과 `ct0` 값을 복사
3. 아래 형식으로 `cookies/x.json` 저장:

```json
{
  "auth_token": "여기에_auth_token_값",
  "ct0": "여기에_ct0_값"
}
```

## 활성화

쿠키를 저장한 뒤 `config/settings.yaml`에서 해당 소스를 켜세요:

```yaml
sources:
  x:
    enabled: true
```

점검: `uv run it-news check` — 쿠키 파일 인식 여부와 만료일을 보여줍니다.

## 쿠키가 만료되면

X 세션 쿠키는 시간이 지나면 만료됩니다. 수집 시 `X 세션 쿠키가 만료되었습니다`
경고가 뜨면 위 과정을 반복해 새로 내보내세요. 만료돼도 다른 소스(Bluesky·RSS·
Threads) 수집은 정상 진행됩니다.
