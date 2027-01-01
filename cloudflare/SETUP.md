# Cloudflare Worker 설정 가이드

Worker는 두 가지 일을 함. **1부만 해도 아침 자동 실행은 됨.**

| | 하는 일 | 필요한 비밀값 |
|---|---|---|
| 1부 | 매일 06:30 클리핑 자동 실행 | `GH_TOKEN` |
| 2부 (선택) | 텔레그램 `/clip` 같은 명령 즉시 실행, 아침 실행 실패 알림 | `TELEGRAM_BOT_TOKEN`, `ADMIN_CHAT_ID`, `WEBHOOK_SECRET` |

GitHub 자체 예약은 몇 시간씩 늦게 도는 날이 많아, 정시 실행은 Worker가 맡고 GitHub 예약은 예비로 둠.
비용 무료. PC 브라우저 권장. (화면의 메뉴 이름은 업데이트로 조금 다를 수 있음)

---

# 1부. 매일 06:30 자동 실행

## 1단계. GitHub 토큰 만들기 (Worker가 클리핑을 실행하는 열쇠)

1. github.com 로그인 → 오른쪽 위 프로필 사진 → **Settings**
2. 왼쪽 맨 아래 **Developer settings** → **Personal access tokens** → **Fine-grained tokens**
3. **Generate new token**
   - Token name: `news-clipping-worker`
   - Expiration: 1년 (만료되면 같은 방법으로 다시 만들어 3단계 값만 교체)
   - Repository access: **Only select repositories** → `news-clipping` 선택
   - Permissions → Repository permissions → **Actions: Read and write**
     (Metadata: Read-only 는 자동으로 붙음)
4. **Generate token** → `github_pat_...` 로 시작하는 값 복사
   (이 화면을 벗어나면 다시 볼 수 없음. 대화방이나 저장소에 붙여넣지 말 것)

## 2단계. Cloudflare에 저장소 연결

1. dash.cloudflare.com 가입 → **Workers & Pages** → **Create** → GitHub 저장소 `news-clipping` 연결
   - Worker 이름: `news-clipping` (저장소의 `wrangler.jsonc`에 적힌 이름과 같아야 함)
   - Production branch: `main`, Build command: 비움, Deploy command: `npx wrangler deploy`, Root directory: `/`
2. Worker 화면 → **Settings** → **Builds** → **Build watch paths** 를 아래처럼 바꿈
   - Include paths: `*` 를 지우고 `wrangler.jsonc` 와 `cloudflare/*` 두 개
   - Exclude paths: 그대로 둠
   - 이유: 클리핑 결과가 매일 저장소에 올라가서, 그대로 두면 그때마다 불필요하게 다시 배포됨
3. **Deployments** 에서 마지막 빌드가 성공인지 확인. 실패했으면 그 빌드를 열어 **Retry**
4. **Settings** → **Trigger events** → Cron triggers 에 `30 21 * * *` 이 보이면 정상 (UTC 기준, 한국시간 06:30)

> 실행 시각과 `GH_REPO` 값은 `wrangler.jsonc` 에서 자동으로 들어감. 화면에서 따로 넣지 않음.
> 시각을 바꿀 때도 화면이 아니라 `wrangler.jsonc` 의 `crons` 를 고침 (화면에서 바꾸면 다음 배포 때 되돌아감)

## 3단계. GitHub 토큰 넣기

Worker 화면 → **Settings** → **Runtime variables and secrets** → **Add**

| Type | Name | Value |
|---|---|---|
| Secret | `GH_TOKEN` | 1단계 `github_pat_...` |

저장하고 **Deploy**.

- 반드시 위쪽 **Runtime** 칸에 넣을 것. 아래 **Builds** 안의 Variables and secrets 는 배포할 때만 쓰는 값이라 여기 넣으면 동작 안 함
- Secret 은 이후 자동 배포가 되어도 지워지지 않음

## 4단계. 확인

**바로 확인**: Worker 주소(Worker 화면의 **Domains** 에 표시) 뒤에 `/check` 를 붙여 브라우저로 열기.
`✅ 정상` 이 나오면 토큰이 맞음. 클리핑이 실행되거나 전송되지는 않음.

다음 날 06:30 이후 GitHub → **Actions** 에 `news-clipping (auto)` 기록이 있으면 성공.

- 처음 설정하거나 시각을 바꾼 뒤 적용까지 최대 15분 걸림
- 그날 이미 그룹으로 보냈으면 자동 실행은 건너뜀 (중복 방지)

---

# 2부 (선택). 텔레그램 명령

```
[텔레그램 /resend] → [Cloudflare Worker] → [GitHub Actions clipping.yml] → [텔레그램 전송]
```

## 5단계. 값 3개 준비

| 이름 | 값 |
|---|---|
| `TELEGRAM_BOT_TOKEN` | 텔레그램 `@BotFather` → `/mybots` → 내 봇 → **API Token** (또는 PC의 `.env`) |
| `ADMIN_CHAT_ID` | PC의 `.env` 파일 `ADMIN_CHAT_ID` (없으면 텔레그램 `@userinfobot`에게 아무 말 → `Id` 숫자) |
| `WEBHOOK_SECRET` | 새로 정하는 암호. 영문·숫자·`_`·`-` 만으로 20자 이상 |

GitHub Secrets에 넣은 값은 다시 볼 수 없으니 위 경로에서 확인.

## 6단계. Worker에 비밀값 넣기

3단계와 같은 화면에서 위 3개를 모두 **Secret** 으로 추가하고 **Deploy**.
이름은 대소문자까지 정확히.

## 7단계. 텔레그램에 Worker 주소 등록 (웹훅)

Worker 주소는 Worker 화면의 **Domains** 에서 확인: `https://news-clipping.<내계정이름>.workers.dev`

브라우저 주소창에 아래를 **한 줄로** 만들어 붙여넣고 엔터
(`< >` 부분을 내 값으로 바꾸고, `< >` 기호는 지움)

```
https://api.telegram.org/bot<봇토큰>/setWebhook?url=<Worker주소>&secret_token=<WEBHOOK_SECRET 값>
```

성공 화면: `{"ok":true,"result":true,"description":"Webhook was set"}`

확인용 주소 (`url` 에 Worker 주소가 보이면 정상):
```
https://api.telegram.org/bot<봇토큰>/getWebhookInfo
```

## 8단계. 테스트

봇 개인 대화방에서 순서대로:

1. `/help` → 바로 명령 안내가 오면 연결 성공
2. `/status` → 최근 실행 기록 3개
3. `/preview` → "⏳ 미리보기 수집 시작함" → 3~4분 뒤 개인 대화방으로 클리핑 도착

---

## 문제 해결

| 증상 | 원인 / 조치 |
|---|---|
| Cloudflare 빌드 실패 | Worker 이름이 `wrangler.jsonc` 의 `news-clipping` 과 같은지, Root directory 가 `/` 인지 확인 |
| 06:30이 지나도 Actions에 `(auto)` 기록이 없음 | Cron triggers 에 `30 21 * * *` 이 있는지, Runtime 칸에 `GH_TOKEN` 이 있는지 확인. Worker 화면 **Observability** 에서 오류 내용 확인 |
| 명령 보내도 아무 답 없음 | `getWebhookInfo`의 `last_error_message` 확인. `403`이면 웹훅 암호가 6단계·7단계에서 서로 다름 → 7단계 다시 |
| "⚠️ 실행 요청 실패: GitHub 401" | GH_TOKEN 오타 또는 만료 → 1단계 다시 만들고 3단계 값 교체 |
| "⚠️ 실행 요청 실패: GitHub 403/404" | 토큰 권한에 news-clipping 저장소·Actions Read and write 빠짐 |
| "⚠️ 아침 자동 실행 요청 실패: GitHub 422" | 저장소의 `clipping.yml`에 `auto` 모드가 없음 → 최신 코드가 main에 합쳐졌는지 확인 |
| 답은 오는데 클리핑이 안 옴 | GitHub → Actions → news-clipping 실행 기록에서 빨간 ❌ 눌러 오류 확인 |

## 텔레그램 명령 되돌리기 (예전 방식으로)
1. 브라우저: `https://api.telegram.org/bot<봇토큰>/deleteWebhook`
2. `.github/workflows/commands.yml` 의 `schedule` 두 줄 주석(#) 해제
