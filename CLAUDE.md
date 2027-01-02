# CLAUDE.md — 뉴스 클리핑 v2

## 목적
매일 06:30 KST(GitHub Actions), 3개 섹터(물류·항공·해운 / 에너지 / 지배구조·지주회사) 뉴스를 수집해
중요도순 총 20건(분야별 3~8건) 선정 → 날짜별 HTML 대시보드(GitHub Pages) → 텔레그램(링크·버튼 순서는 📊대시보드 먼저, ⚡텔레그램에서 보기는 그 뒤. 요약형 teaser, A안 번호 목록 `tg_teaser_layout: list`: 분야별 상위 3건 + 기사 사이 빈 줄 + '더 보기'로 대시보드 유도, 메시지 1개).
사용자: 셀사이드 애널리스트(운송·에너지·지주). 코딩 입문자이므로 쉬운 설명·깔끔한 파일 정리 우선.

## 구조 / 흐름
- `clipping.py` : 진입점. collect → rank → write_dashboard → telegram send
- `src/collector.py` : 네이버 뉴스 API(description=요약문, originallink) + Google News RSS(ko/en). 중복 시 요약문 있는 쪽 정보로 병합. 타 증권사 리서치 인용 기사(제목에 증권사명+인용부호/목표가·리포트 등, 미래에셋 제외)는 `is_broker_research`로 제외 + Claude 프롬프트에도 제외 규칙
- 네이버 정책 변경(2027-01-25~): display 20·start≤181·sort=date 폐지 → `fetch_naver`가 시행일부터 자동으로 관련도순 20건×3쪽 방식 전환 (시험: 환경변수 NAVER_POLICY=new/old). 약관상 AI 입력 제한(2026-09) 대응 = B+ 방식 `src/pagemeta.py`: 네이버는 기사 주소 찾기에만, Claude에 넣는 제목·요약문은 언론사 페이지 og:title/og:description(구글 제목 있으면 그것). 못 찾으면 후보 제외. 분야별 성공률이 50% 미만이어도 네이버 글은 넣지 않고, 후보가 절반 넘게 줄면 구글 제목 기사로 채움(횟수는 fallback_runs). config `naver_ai_safe`, 통계는 data/날짜_dropped.json의 naver_ai_safe
- `src/ranker.py` : Claude Messages API(requests 직접 호출) 1콜/카테고리, JSON 응답. 답 형식이 어긋나거나 일시 오류(429·5xx)면 3번까지 다시 물음. 그래도 실패·키 없음 → 키워드 점수(한 분야라도 이러면 그룹 전송 보류)
- `src/render.py` : 단일 HTML(데이터 내장), output/YYYY-MM-DD.html + index.html. 디자인은 `templates/`(dashboard.html, issues.html, base.css, base.js). 디자인을 바꾸고 지난 날짜 화면까지 다시 그리려면 render.py의 MARK 숫자를 올림
- `src/issues.py` : 이슈별 화면 output/issues.html. 최근 `issue_days`(30)일 기사를 config `issues`의 단어로 묶음(제목 기준, except 단어는 지우고 찾음). 실패해도 오늘 화면과 전송은 계속됨
  - 1면(맨 위 큰 기사)은 `src/front.py`가 자동으로 고름: 중요도 `front_min_score`(8) 이상만, 동점이면 `coverage` 회사 → 같은 이슈로 묶인 기사 수 → `issues`에 드는 기사 → 최신. 없거나 키워드 모드면 1면 없이 분야별 첫 기사만
  - 색은 base.css 맨 위 한 곳(FT 살구색 바탕, 분야별 청록·주황·남보라 `.k-분야id`, 강조 자주색). 숫자는 dashboard.html의 `num`이 찾음: 1면과 분야 첫 기사는 제목에 있는 숫자만, 목록은 요약의 숫자도
- `src/telegram_send.py` : parse_mode=HTML, 4000자 단위 분할, 400 오류 시 평문 재전송
  - 제목은 굵은 일반 글씨(링크 색 변경 불가), 원문 링크는 메타 줄 끝 '원문↗'으로 분리. 링크는 📊대시보드 → ⚡텔레그램에서 바로 보기 순서, 나뉜 메시지마다 맨 밑에도 📊대시보드 링크
- `src/telegraph.py` : telegra.ph 페이지 발행 → 텔레그램 인스턴트 뷰로 앱 안에서 바로 열림. 실패 시 대시보드 링크만. config `tg_instant_view`로 끄기 가능, 선택 Secret TELEGRAPH_TOKEN
- `src/dedupe.py` : 분야별 선정 후 분야를 넘어 같은 기사·같은 이슈 1건만 (Claude 묶기 1콜, 실패 시 드문 단어 가중 겹침). ranker는 picks_per_category(10)건 뽑고(4점 미만도 최소 5건까지 '예비'로 받음) allocate가 분야별 최대 8건. 3건 미만 분야는 backfill이 예비→미선정 후보 순으로, 다른 기사와 겹치지 않는 것만 채움
- `data/YYYY-MM-DD_dropped.json` : 그날 빠진 기사와 사유(최근 전송/점수 미달/같은 이슈/배분 한도/Claude 미선정)
- `data/sent_history.json` : 최근 N일 보낸 기사 재전송 방지
- 실행: Cloudflare Worker Cron Trigger(30 21 * * * UTC = 06:30 KST) → `.github/workflows/clipping.yml` workflow_dispatch(mode=auto). GitHub 자체 schedule은 몇 시간씩 늦어 예비용. auto·schedule은 오늘 이미 그룹으로 보냈으면 건너뜀(중복 방지). 수동은 mode=send/preview/resend
- 결과 data/·output/ 은 워크플로가 저장소에 커밋, output/ 은 GitHub Pages로 게시 (dashboard_url)
- Worker 배포: Cloudflare가 저장소에 연결됨(Worker 이름 news-clipping). `wrangler.jsonc`·`cloudflare/`가 main에서 바뀌면 자동 배포(Build watch paths로 매일 클리핑 커밋은 제외). 실행 시각은 화면이 아니라 wrangler.jsonc의 crons에서 바꿈. 06:30 실행에 필요한 비밀값은 GH_TOKEN 하나, 텔레그램 값은 명령·실패 알림용
- 텔레그램 명령: Cloudflare Worker(`cloudflare/worker.js`, 웹훅 → workflow_dispatch) 사용. 설정법 `cloudflare/SETUP.md`. 예전 폴링 방식(`commands.yml`+`commands.py`)은 GitHub cron이 하루 2회 수준으로 밀려 schedule 주석 처리(수동 실행만 남김). 웹훅과 getUpdates는 동시 사용 불가
- 비밀값: GitHub Secrets 6개 (ANTHROPIC_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, ADMIN_CHAT_ID, NAVER_CLIENT_ID, NAVER_CLIENT_SECRET)
- PC(윈도우) 실행 파일(*.bat, install_schedule.ps1)은 보조용. 클라우드와 동시에 예약 실행하지 말 것(중복 전송)

## 규칙
- 텔레그램 문체: 음슴체, 첫 줄 "미래에셋 류제현", 끝 "t.me/RYU_THE" + 그 아래 회사 SNS 안내문구(공시·뉴스 기반, config `disclaimer`). Telegraph 페이지에도 동일 문구
- 공개되는 화면(output/*.html)과 글에는 모두 안내문구(config `disclaimer`)가 있어야 함(사용자 2027-01-02). `test_every_public_page_has_notice`가 확인
- 비밀키는 `.env`에만. config.json·코드에 키 넣지 말 것
- 외부 패키지는 requests만 (설치 부담 최소화)
- .bat/.ps1은 ASCII 전용 + CRLF (윈도우 인코딩 문제 방지)
- 요약 근거는 제목+요약문만. 원문에 없는 숫자가 든 요약 줄은 코드로 삭제(_grounded). 요약문 없는 기사는 basis=title → '제목 기반' 표시

## 이전 버전
`../news_telegram_bot/` = v1 (NewsAPI 영문, 명령어형 봇). 참고용으로만 보관.
