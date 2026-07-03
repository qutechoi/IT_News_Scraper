# 자동 실행 (스케줄링)

하루 2회(예: 08:00, 20:00 KST) 자동 수집하도록 설정하는 방법입니다.
macOS에서는 **launchd를 권장**합니다 — 지정 시각에 절전 중이었어도 깨어난 뒤
놓친 작업을 실행해 주기 때문입니다.

> 아래 예시의 `/path/to/IT_News_Scraper`는 **본인의 프로젝트 절대경로**로,
> `/path/to/uv`는 `which uv` 결과(보통 `~/.local/bin/uv`)로 바꿔 주세요.
> (launchd plist는 `~`를 확장하지 못하므로 반드시 절대경로를 적어야 합니다.)

먼저 로그 폴더를 만들어 둡니다:

```bash
mkdir -p /path/to/IT_News_Scraper/state/logs
```

## 방법 A — launchd (권장)

`~/Library/LaunchAgents/com.example.it-news.plist` 파일을 아래 내용으로 생성합니다.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.example.it-news</string>
    <key>ProgramArguments</key>
    <array>
        <string>/path/to/uv</string>
        <string>run</string>
        <string>--project</string>
        <string>/path/to/IT_News_Scraper</string>
        <string>it-news</string>
        <string>collect</string>
    </array>
    <key>StartCalendarInterval</key>
    <array>
        <dict><key>Hour</key><integer>8</integer><key>Minute</key><integer>0</integer></dict>
        <dict><key>Hour</key><integer>20</integer><key>Minute</key><integer>0</integer></dict>
    </array>
    <key>StandardOutPath</key>
    <string>/path/to/IT_News_Scraper/state/logs/collect.out.log</string>
    <key>StandardErrorPath</key>
    <string>/path/to/IT_News_Scraper/state/logs/collect.err.log</string>
    <key>RunAtLoad</key>
    <false/>
</dict>
</plist>
```

등록·시작:

```bash
launchctl load ~/Library/LaunchAgents/com.example.it-news.plist
launchctl start com.example.it-news        # 즉시 한 번 실행해 확인
tail -f /path/to/IT_News_Scraper/state/logs/collect.out.log
```

해제:

```bash
launchctl unload ~/Library/LaunchAgents/com.example.it-news.plist
```

## 방법 B — cron

```bash
crontab -e
```

```cron
0 8,20 * * * cd /path/to/IT_News_Scraper && /path/to/uv run it-news collect >> state/logs/cron.log 2>&1
```

> cron은 실행 예정 시각에 컴퓨터가 절전/종료 상태였다면 그 회차를 건너뜁니다.

## 실행 확인

- 성공: 종료 코드 0, `output/latest.json`의 `generated_at`이 갱신됨
- 모든 활성 소스 실패: 종료 코드 2 (로그에서 원인 확인)
- 디버깅: `uv run it-news check` 로 설정·쿠키·DB 상태 점검
