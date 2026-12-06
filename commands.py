"""텔레그램 명령 확인 (GitHub Actions에서 5분마다 실행).

본인 개인 대화방(ADMIN_CHAT_ID)에서 온 /clip /preview /resend /status /help 만 처리.
실행 명령이면 GITHUB_OUTPUT 에 mode=send|preview|resend 를 남기고,
워크플로가 이어서 clipping.yml 을 실행함.
"""
import calendar
import os
import time

import requests

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"].strip()
ADMIN = os.environ.get("ADMIN_CHAT_ID", "").strip()
REPO = os.environ.get("GITHUB_REPOSITORY", "")
GH_TOKEN = os.environ.get("GITHUB_TOKEN", "")
API = f"https://api.telegram.org/bot{TOKEN}"
STALE_SEC = 20 * 60          # 20분 넘은 명령은 실행하지 않음 (뒤늦은 전송 방지)

RUN = {
    "/clip":    ("send",    "⏳ 접수함. 3~4분 뒤 그룹으로 전송됨"),
    "/preview": ("preview", "⏳ 접수함. 3~4분 뒤 이 대화방으로만 전송됨"),
    "/resend":  ("resend",  "⏳ 접수함. 1~2분 뒤 오늘 결과를 그룹으로 다시 보냄"),
}
HELP = ("📰 <b>뉴스 클리핑 명령</b>\n\n"
        "/clip — 지금 수집해서 그룹으로 전송\n"
        "/preview — 지금 수집해서 나에게만 전송\n"
        "/resend — 오늘 결과 재전송 (재수집 없음)\n"
        "/status — 최근 실행 상태\n"
        "/help — 이 안내\n\n"
        "<i>명령은 5분 간격으로 확인함 (GitHub 사정에 따라 최대 15분 정도 걸릴 수 있음)</i>")


def reply(text: str) -> None:
    requests.post(f"{API}/sendMessage", json={"chat_id": ADMIN, "text": text, "parse_mode": "HTML",
                                              "link_preview_options": {"is_disabled": True}}, timeout=15)


def status() -> str:
    r = requests.get(f"https://api.github.com/repos/{REPO}/actions/workflows/clipping.yml/runs?per_page=3",
                     headers={"Authorization": f"Bearer {GH_TOKEN}", "Accept": "application/vnd.github+json"},
                     timeout=15)
    if not r.ok:
        return f"⚠️ 상태 조회 실패 ({r.status_code})"
    runs = r.json().get("workflow_runs", [])
    if not runs:
        return "아직 실행 기록 없음"
    lines = ["📋 <b>최근 실행</b>"]
    for x in runs:
        if x["status"] != "completed":
            icon = "⏳ 진행 중"
        else:
            icon = "✅ 성공" if x["conclusion"] == "success" else f"❌ {x['conclusion']}"
        utc = calendar.timegm(time.strptime(x["created_at"], "%Y-%m-%dT%H:%M:%SZ"))
        t = time.strftime("%m/%d %H:%M", time.localtime(utc))            # TZ=Asia/Seoul 기준
        how = "자동" if x["event"] == "schedule" else "수동"
        lines.append(f'{icon} · {t} · {how} · <a href="{x["html_url"]}">기록</a>')
    return "\n".join(lines)


def main() -> None:
    if not ADMIN:
        print("ADMIN_CHAT_ID 없음 → 종료"); return
    updates = requests.get(f"{API}/getUpdates", params={"timeout": 0, "limit": 100}, timeout=20).json().get("result", [])
    if not updates:
        print("새 명령 없음"); return

    mode, now = "", time.time()
    for u in updates:
        m = u.get("message") or u.get("edited_message") or {}
        if str((m.get("chat") or {}).get("id")) != ADMIN or not m.get("text"):
            continue                                   # 본인 개인 대화방 외에는 무시
        cmd = m["text"].strip().split()[0].split("@")[0].lower()
        age = now - m.get("date", now)
        if cmd in RUN:
            if age > STALE_SEC:
                reply(f"⚠️ {int(age // 60)}분 전 {cmd} 명령은 오래돼서 실행하지 않음. 필요하면 다시 보내주세요")
            elif not mode:                             # 한 번에 하나만 실행
                mode = RUN[cmd][0]
                reply(RUN[cmd][1])
            else:
                reply(f"ℹ️ 이미 다른 명령이 접수돼서 {cmd} 는 건너뜀. 끝난 뒤 다시 보내주세요")
        elif cmd == "/status":
            reply(status())
        else:
            reply(HELP)

    # 처리한 메시지 확인 처리 (다음 확인 때 다시 안 읽힘)
    requests.get(f"{API}/getUpdates", params={"offset": updates[-1]["update_id"] + 1, "timeout": 0}, timeout=20)
    print("mode =", mode or "(없음)")
    if mode and os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"mode={mode}\n")


if __name__ == "__main__":
    main()
