"""GitHub Secrets 입력 도우미: .env 값을 하나씩 클립보드에 복사 (화면에는 값이 안 보임)."""
import subprocess
from pathlib import Path

import sys
if len(sys.argv) > 1 and sys.argv[1] == "worker":      # Cloudflare Worker용
    NAMES = ["TELEGRAM_BOT_TOKEN", "ADMIN_CHAT_ID", "WEBHOOK_SECRET"]
    URL = "https://dash.cloudflare.com/?to=/:account/workers-and-pages"
    TITLE, HINT = "Cloudflare Worker 비밀값 입력 도우미", "Worker → Settings → Variables and Secrets → Add (Type: Secret)"
else:                                                  # GitHub Secrets용
    NAMES = ["ANTHROPIC_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID",
             "ADMIN_CHAT_ID", "NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET"]
    URL = "https://github.com/jayryu77-analyst/news-clipping/settings/secrets/actions/new"
    TITLE, HINT = "GitHub Secrets 입력 도우미", "'Add secret' 누른 뒤 'New repository secret' 클릭"

env = {}
for line in (Path(__file__).resolve().parent / ".env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.strip().startswith("#"):
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")

def copy(text: str) -> None:
    subprocess.run("clip", input=text.encode("utf-16-le"), check=True, shell=True)

print("=" * 60)
print("  " + TITLE)
print("=" * 60)
print("  브라우저에서 아래 주소를 열어두세요 (Enter 치면 자동으로 열림)")
print("  " + URL)
input("\n  준비되면 Enter ")
subprocess.run(f'start "" "{URL}"', shell=True)
for i, name in enumerate(NAMES, 1):
    val = env.get(name, "")
    print(f"\n  [{i}/{len(NAMES)}] 이름 칸에 입력:  {name}")
    if not val:
        print("        ⚠ .env 에 값이 없음 → 건너뜀"); continue
    copy(val)
    print(f"        값 칸에 Ctrl+V  (값 {len(val)}자, 클립보드에 복사됨)")
    print("        " + HINT)
    input("        끝났으면 Enter ")
copy("")
print(f"\n  ✔ {len(NAMES)}개 완료. 클립보드는 비웠음. 이 창은 닫아도 됨.")
