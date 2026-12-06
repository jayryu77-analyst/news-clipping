"""API 키를 .env 에 저장하고 바로 작동 여부를 확인하는 도우미 (메모장 불필요)."""
import os
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".env"


def set_env_value(key: str, value: str) -> None:
    lines = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
    out, found = [], False
    for line in lines:
        if line.strip().startswith(f"{key}="):
            out.append(f"{key}={value}"); found = True
        else:
            out.append(line)
    if not found:
        out.append(f"{key}={value}")
    ENV.write_text("\r\n".join(out) + "\r\n", encoding="utf-8")


def check_claude(api_key: str) -> tuple[bool, str]:
    try:
        r = requests.get("https://api.anthropic.com/v1/models",
                         headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"}, timeout=15)
    except requests.RequestException as e:
        return False, f"인터넷 연결 문제: {e}"
    if r.status_code == 200:
        return True, "키 정상 작동 확인"
    if r.status_code == 401:
        return False, "키가 올바르지 않음 (다시 복사해서 붙여넣기)"
    return False, f"응답 코드 {r.status_code}: {r.text[:150]}"


def main():
    print("=" * 52)
    print("  Claude API 키 입력")
    print("=" * 52)
    print("  platform.claude.com 에서 복사한 키(sk-ant-로 시작)를")
    print("  여기에 붙여넣고 Enter 를 누르세요.")
    print("  (붙여넣기: Ctrl+V 또는 마우스 오른쪽 클릭)\n")
    key = input("  키: ").strip().strip('"').strip("'")
    if not key:
        print("\n  입력이 없어 종료함."); return
    if not key.startswith("sk-ant-"):
        print("\n  ⚠ 'sk-ant-'로 시작하지 않음. 키를 다시 확인하세요."); return

    set_env_value("ANTHROPIC_API_KEY", key)
    print(f"\n  ✔ .env 에 저장 완료 ({key[:10]}…{key[-4:]})")
    print("  키 확인 중...")
    ok, msg = check_claude(key)
    print(("  ✔ " if ok else "  ✖ ") + msg)
    if ok:
        print("\n  다음 단계: 2_preview.bat 실행 → 대시보드 상단이 'Claude 선정·요약'이면 성공")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("\n  오류:", e)
    sys.exit(0)
