# 📰 뉴스 클리핑 (Morning Clipping)

물류·항공·해운 / 에너지 / 지배구조·지주회사 뉴스를 매일 아침 모아
중요도 순으로 20건을 골라 **텔레그램(카드형 텍스트 + 그날 대시보드 링크·버튼)**으로 보내고,
**웹 대시보드**를 GitHub Pages에 올립니다.

- 대시보드: https://jayryu77-analyst.github.io/news-clipping/
- 실행 장소: GitHub Actions (PC가 꺼져 있어도 동작)
- 자동 실행: 매일 **06:30 KST** (Cloudflare Worker가 실행 신호를 보냄. 설정: `cloudflare/SETUP.md` 1부)

---

## 1. 처음 한 번만 설정

### ① 비밀값 6개 넣기
저장소 **Settings → Secrets and variables → Actions → New repository secret** 에서 하나씩 추가

| Name | 값 |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API 키 (`sk-ant-…`) |
| `TELEGRAM_BOT_TOKEN` | 텔레그램 봇 토큰 |
| `TELEGRAM_CHAT_ID` | 그룹 ID (`-`로 시작하는 숫자) |
| `ADMIN_CHAT_ID` | 본인 개인 대화방 ID (미리보기·오류 알림용) |
| `NAVER_CLIENT_ID` | 네이버 검색 API Client ID |
| `NAVER_CLIENT_SECRET` | 네이버 검색 API Client Secret |

값은 PC의 `news_clipping_v2/.env` 파일에 그대로 들어 있습니다. 비밀값은 코드·파일에 남지 않습니다.

### ② 웹 대시보드 켜기
**Settings → Pages → Build and deployment → Source: GitHub Actions** 선택

---

## 2. 핸드폰으로 쓰는 법

**GitHub 앱** → 이 저장소 → **Actions** → `news-clipping` → **Run workflow**

| mode | 동작 |
|---|---|
| `send` | 지금 수집해서 그룹으로 전송 |
| `preview` | 지금 수집해서 나에게만 전송 (그룹 X) |
| `resend` | 오늘 결과를 다시 수집하지 않고 그룹으로 재전송 |
| `auto` | 아침 자동 실행용. 오늘 이미 그룹으로 보냈으면 건너뜀 |

실행 기록·오류도 같은 화면에서 확인할 수 있습니다.

### 텔레그램 명령
**@MiraeTHEnewsBot 개인 대화방**에서 보내면 됨 (본인 대화방 명령만 처리, 그룹 멤버는 실행 불가)

| 명령 | 동작 |
|---|---|
| `/clip` | 지금 수집해서 그룹으로 전송 |
| `/preview` | 지금 수집해서 나에게만 전송 |
| `/resend` | 오늘 결과 재전송 (재수집 없음) |
| `/status` | 최근 실행 상태 |
| `/help` | 명령 안내 |

- 5분마다 명령을 확인함 (`.github/workflows/commands.yml`) → 실행까지 보통 5~15분
- 20분 넘게 지난 명령은 뒤늦게 실행하지 않고 안내만 보냄
- 텔레그램 명령은 `cloudflare/worker.js`(Cloudflare Worker) 방식 사용. 설정법: `cloudflare/SETUP.md`

---

## 3. 바꾸고 싶을 때 (`config.json`)

| 항목 | 설명 |
|---|---|
| `queries_ko` / `queries_en` | 분야별 검색어 |
| `total_picks` | 하루 전체 기사 수 (기본 20) |
| `min_per_category` / `max_per_category` | 분야별 최소·최대 (기본 3~8), 그 사이는 중요도순 자동 배분 |
| `tg_style` | `teaser`(기본: 분야별 상위 3건 + 대시보드 유도) / `card` / `brief` / `compact` |
| `tg_teaser_per_category` | teaser에서 분야별로 보여줄 기사 수 (기본 3) |
| `tg_text` / `tg_html` / `tg_image` | 텍스트 / 대시보드 파일 첨부(기본 끔, 링크로 대체) / 요약 이미지 전송 여부 |
| `send_on_fallback` | `false`면 Claude 실패한 날 그룹 전송 보류 (개인 대화방으로 알림) |
| `lookback_hours` | 수집 기간 (기본 24시간, 월요일 72시간) |

실행 시각 변경: `wrangler.jsonc`의 `crons` (UTC 기준, 한국시간 −9시간). Cloudflare 화면에서 바꾸면 다음 배포 때 되돌아감

---

## 4. 구조
```
clipping.py              실행 파일 (수집 → 선정 → 대시보드 → 전송)
config.json              검색어·옵션
src/collector.py         네이버 뉴스 API + Google News RSS 수집, 중복 제거
src/ranker.py            Claude 선정·음슴체 요약, 숫자 검증, 키워드 대체
src/render.py            대시보드 HTML (날짜별 화면)
src/front.py             맨 위에 크게 실을 기사 고르기 (config.json 의 front_min_score, coverage)
src/issues.py            이슈별 화면 (config.json 의 issues 단어로 지난 기사를 묶음)
templates/               두 화면의 디자인 (base.css 색·글자, base.js 검색·테마)
tests/                   화면 만들기 시험 (python -m unittest discover tests)
src/telegram_send.py     텔레그램 전송 (텍스트·파일·이미지)
.github/workflows/       GitHub Actions 자동 실행 설정
cloudflare/worker.js     아침 06:30 자동 실행 + 텔레그램 명령 접수용 Worker
wrangler.jsonc           Worker 배포 설정 (이름, 실행 시각)
data/                    날짜별 결과 JSON, 중복 방지 기록 (자동 저장)
output/                  날짜별 대시보드 HTML (자동 저장, Pages로 게시)
*.bat                    PC(윈도우)에서 직접 돌릴 때 쓰는 실행 파일
```
