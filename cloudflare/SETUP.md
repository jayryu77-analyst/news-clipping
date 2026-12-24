# 텔레그램 명령 즉시 실행 — Cloudflare Worker 설정 가이드

## 왜 필요한가
- 기존 방식(`commands.yml`, 5분마다 확인)은 GitHub가 예약 실행을 하루 2번 정도만 돌려서
  `/resend` 같은 명령이 몇 시간 뒤에야 읽히고 "N분 전 명령은 오래돼서 실행하지 않음"으로 끝났음
- Worker 방식: 텔레그램 명령 → **즉시** Worker → GitHub Actions 실행 → 1~4분 뒤 결과 도착

```
[텔레그램 /resend] → [Cloudflare Worker] → [GitHub Actions clipping.yml] → [텔레그램 전송]
```

소요 시간 15~20분, 비용 무료. PC 브라우저에서 하는 것을 권장.
(Cloudflare·GitHub 화면의 메뉴 이름은 업데이트로 조금 다를 수 있음)

---

## 0단계. 준비물 2개 확인

| 항목 | 어디서 확인 |
|---|---|
| 텔레그램 봇 토큰 | 텔레그램 `@BotFather` → `/mybots` → 내 봇 → **API Token** (또는 PC의 `.env` 파일 `TELEGRAM_BOT_TOKEN`) |
| 내 채팅 ID (ADMIN_CHAT_ID) | PC의 `.env` 파일 `ADMIN_CHAT_ID` (없으면 텔레그램 `@userinfobot`에게 아무 말 → `Id` 숫자) |

> GitHub Secrets에 넣은 값은 다시 볼 수 없으니 위 경로에서 확인

---

## 1단계. GitHub 토큰 만들기 (Worker가 Actions를 실행하는 열쇠)

1. github.com 로그인 → 오른쪽 위 프로필 사진 → **Settings**
2. 왼쪽 맨 아래 **Developer settings** → **Personal access tokens** → **Fine-grained tokens**
3. **Generate new token**
   - Token name: `news-clipping-worker`
   - Expiration: `1 year` (만료되면 같은 방법으로 다시 만들어 5단계 값만 교체)
   - Repository access: **Only select repositories** → `news-clipping` 선택
   - Permissions → Repository permissions → **Actions: Read and write**
     (Metadata: Read-only 는 자동으로 붙음)
4. **Generate token** → `github_pat_...` 로 시작하는 값 **복사해서 메모장에 보관**
   (이 화면을 벗어나면 다시 볼 수 없음)

---

## 2단계. Cloudflare 가입 + Worker 만들기

1. dash.cloudflare.com 접속 → 무료 가입(이메일 인증)
2. 왼쪽 메뉴 **Workers & Pages** (또는 Compute → Workers & Pages) → **Create**
3. **Create Worker** (Hello World 템플릿) → 이름 `news-clipping-bot` → **Deploy**
4. 배포 완료 화면에서 **Edit code**
5. 왼쪽 코드 창 내용을 **전부 지우고**, 저장소의 `cloudflare/worker.js` 내용을 통째로 붙여넣기
   - GitHub 웹에서 `cloudflare/worker.js` 열기 → 오른쪽 위 복사 아이콘(Copy raw file)
6. 오른쪽 위 **Deploy** 클릭
7. Worker 주소를 메모: `https://news-clipping-bot.<내계정이름>.workers.dev`
   (Worker 개요 화면의 **Domains & Routes** 또는 상단에 표시)

---

## 3단계. 웹훅 암호 정하기

영문·숫자·`_`·`-` 만으로 20자 이상 아무렇게나. 예: `ryuClip_2026_x7Kq9pLm3`
→ 메모장에 보관 (4단계, 5단계에서 똑같이 2번 씀)

---

## 4단계. Worker에 비밀값 넣기

Worker 화면 → **Settings** → **Variables and Secrets** → **Add**

| Type | Variable name | Value |
|---|---|---|
| Secret | `TELEGRAM_BOT_TOKEN` | 0단계 봇 토큰 |
| Secret | `ADMIN_CHAT_ID` | 0단계 내 채팅 ID (숫자) |
| Secret | `GH_TOKEN` | 1단계 `github_pat_...` |
| Secret | `WEBHOOK_SECRET` | 3단계 암호 |
| Text | `GH_REPO` | `jayryu77-analyst/news-clipping` |

다 넣고 **Deploy** (또는 Save and deploy)

> 이름은 대소문자까지 정확히. 한 글자라도 다르면 동작 안 함

---

## 5단계. 텔레그램에 Worker 주소 등록 (웹훅)

브라우저 주소창에 아래를 **한 줄로** 만들어 붙여넣고 엔터
(`< >` 부분을 내 값으로 바꾸고, `< >` 기호는 지움)

```
https://api.telegram.org/bot<봇토큰>/setWebhook?url=<Worker주소>&secret_token=<웹훅암호>
```

예시:
```
https://api.telegram.org/bot123456:ABCdef.../setWebhook?url=https://news-clipping-bot.jay.workers.dev&secret_token=ryuClip_2026_x7Kq9pLm3
```

성공 화면: `{"ok":true,"result":true,"description":"Webhook was set"}`

확인용 주소 (`url` 에 Worker 주소가 보이면 정상):
```
https://api.telegram.org/bot<봇토큰>/getWebhookInfo
```

---

## 6단계. 테스트

봇 개인 대화방에서 순서대로:

1. `/help` → 바로 명령 안내가 오면 연결 성공
2. `/status` → 최근 실행 기록 3개
3. `/preview` → "⏳ 미리보기 수집 시작함" → 3~4분 뒤 개인 대화방으로 클리핑 도착

---

## 7단계. 매일 06:30 자동 실행 켜기

GitHub 예약은 몇 시간씩 늦게 도는 날이 많아, 정시 실행은 Worker가 맡음.

1. Worker 화면 → **Edit code** → 저장소의 `cloudflare/worker.js` 내용으로 전부 바꾸고 **Deploy**
2. Worker 화면 → **Settings** → **Triggers**(또는 Trigger Events) → **Add** → **Cron Triggers**
3. Cron 식에 `30 21 * * *` 입력 후 저장 (UTC 기준이라 한국 시간 06:30)

- 비밀값은 4단계에서 넣은 것을 그대로 씀. 새로 넣을 것 없음
- GitHub 예약은 예비로 남겨 둠. 늦게 돌아도 오늘 이미 보냈으면 건너뜀
- 직접 `/clip` 을 먼저 보낸 날도 자동 실행은 건너뜀
- 처음 저장한 뒤 실제로 적용되기까지 시간이 걸릴 수 있음

---

## 문제 해결

| 증상 | 원인 / 조치 |
|---|---|
| 명령 보내도 아무 답 없음 | `getWebhookInfo`의 `last_error_message` 확인. `403`이면 웹훅 암호가 4단계·5단계에서 서로 다름 → 5단계 다시 |
| "⚠️ 실행 요청 실패: GitHub 401" | GH_TOKEN 오타 또는 만료 → 1단계 다시 만들고 4단계 값 교체 |
| "⚠️ 실행 요청 실패: GitHub 403/404" | 토큰 권한에 news-clipping 저장소·Actions Read and write 빠짐 |
| "⚠️ 아침 자동 실행 요청 실패: GitHub 422" | 저장소의 `clipping.yml`에 `auto` 모드가 없음 → 최신 코드가 main에 합쳐졌는지 확인 |
| 답은 오는데 클리핑이 안 옴 | GitHub → Actions → news-clipping 실행 기록에서 빨간 ❌ 눌러 오류 확인 |

## 되돌리기 (예전 방식으로)
1. 브라우저: `https://api.telegram.org/bot<봇토큰>/deleteWebhook`
2. `.github/workflows/commands.yml` 의 `schedule` 두 줄 주석(#) 해제
