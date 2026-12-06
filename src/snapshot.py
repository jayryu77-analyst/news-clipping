"""텔레그램용 요약 이미지(PNG) 생성 — PC에 있는 Edge/Chrome의 '화면 캡처' 기능 사용 (추가 설치 없음)."""
import html
import logging
import os
import shutil
import subprocess
from pathlib import Path

from .util import OUT_DIR

log = logging.getLogger("snapshot")

ACC = {"logistics": "#14a3ad", "energy": "#e08a2e", "governance": "#7c7ff0"}
W = 1080
HEAD_H, BRIEF_LINE_H, SEC_H, ITEM_H, SEC_GAP, FOOT_H = 230, 46, 74, 66, 26, 110

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
]


def find_browser(cfg: dict) -> str:
    for p in [cfg.get("browser_path", "")] + BROWSERS:
        if p and Path(p).exists():
            return p
    for name in ("msedge", "chrome", "google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    return ""


def e(s: str) -> str:
    return html.escape(s or "")


def card_height(result: dict) -> int:
    cats = [c for c in result["categories"] if c["picks"]]
    briefs = sum(1 for c in result["categories"] if c.get("brief"))
    items = sum(len(c["picks"]) for c in cats)
    return HEAD_H + (briefs * BRIEF_LINE_H + 40 if briefs else 0) + len(cats) * (SEC_H + SEC_GAP) + items * ITEM_H + FOOT_H


def card_html(result: dict, cfg: dict) -> str:
    briefs = "".join(f'<div class="br"><span>{c["icon"]}</span>{e(c["brief"])}</div>'
                     for c in result["categories"] if c.get("brief"))
    secs = ""
    for c in result["categories"]:
        if not c["picks"]:
            continue
        rows = ""
        for i, a in enumerate(c["picks"]):
            hot = '<b class="hot">🔥</b>' if a.get("score", 0) >= 8 else ""
            rows += (f'<div class="it"><span class="n">{i+1}</span>'
                     f'<span class="t">{e(a.get("title_ko") or a["title"])}</span>{hot}'
                     f'<span class="s">{e(a.get("source", ""))}</span></div>')
        secs += (f'<section style="--a:{ACC.get(c["id"], "#6ab3f3")}">'
                 f'<h2>{c["icon"]} {e(c["label"])}<em>{len(c["picks"])}건</em></h2>{rows}</section>')
    total = sum(len(c["picks"]) for c in result["categories"])
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{width:{W}px;height:{card_height(result)}px;overflow:hidden;background:#0f1722;color:#e8eef5;
  font-family:"Malgun Gothic","맑은 고딕","Pretendard","Noto Sans KR",sans-serif}}
.wrap{{padding:44px 52px 0}}
.kick{{font:600 22px Consolas,monospace;letter-spacing:4px;color:#7f93a8}}
h1{{font-size:62px;font-weight:800;letter-spacing:-1px;margin-top:6px;line-height:1.1}}
h1 i{{font-style:normal;color:#ff6b5e}}
.by{{font-size:24px;color:#9fb0c2;margin-top:12px}}
.briefs{{margin-top:26px;background:#172334;border-left:6px solid #6ab3f3;border-radius:10px;padding:14px 22px}}
.br{{font-size:25px;line-height:{BRIEF_LINE_H}px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.br span{{margin-right:10px}}
section{{margin-top:{SEC_GAP}px}}
h2{{height:{SEC_H}px;display:flex;align-items:center;gap:12px;font-size:32px;font-weight:800;color:var(--a);
  border-bottom:3px solid var(--a)}}
h2 em{{font-style:normal;font-size:22px;color:#7f93a8;font-weight:600;margin-left:auto}}
.it{{height:{ITEM_H}px;display:flex;align-items:center;gap:16px;border-bottom:1px solid #1e2b3c}}
.n{{flex:none;width:40px;height:40px;border-radius:9px;background:var(--a);color:#0f1722;font-weight:800;
  font-size:22px;display:flex;align-items:center;justify-content:center}}
.t{{flex:1;font-size:27px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.hot{{flex:none;font-size:24px}}
.s{{flex:none;max-width:200px;font-size:20px;color:#7f93a8;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.foot{{height:{FOOT_H}px;display:flex;align-items:center;justify-content:space-between;font-size:22px;color:#7f93a8}}
.foot b{{color:#6ab3f3;font-size:26px}}
</style></head><body><div class="wrap">
<div class="kick">MORNING CLIPPING · {e(result['date_label'])}</div>
<h1>오늘의 <i>뉴스 클리핑</i></h1>
<div class="by">{e(cfg.get('author_header', ''))} · 물류·항공·해운 / 에너지 / 지배구조·지주회사</div>
{f'<div class="briefs">{briefs}</div>' if briefs else ''}
{secs}
<div class="foot"><span>수집 {result.get('collected', 0)}건 → {total}건 선정 · 제목·링크는 아래 메시지</span><b>{e(cfg.get('channel_footer', ''))}</b></div>
</div></body></html>"""


def make_card(result: dict, cfg: dict) -> Path | None:
    """요약 카드 PNG 생성. 브라우저가 없거나 실패하면 None (텍스트만 전송)."""
    browser = find_browser(cfg)
    if not browser:
        log.warning("Edge/Chrome을 찾지 못해 이미지 생략 (config.json의 browser_path로 지정 가능)")
        return None
    OUT_DIR.mkdir(exist_ok=True)
    src = (OUT_DIR / f"card_{result['date']}.html").resolve()
    png = (OUT_DIR / f"card_{result['date']}.png").resolve()
    src.write_text(card_html(result, cfg), encoding="utf-8")
    if png.exists():
        png.unlink()
    profile = (OUT_DIR / ".capture_profile").resolve()   # 열려 있는 브라우저와 분리된 전용 프로필
    cmd = [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
           "--no-default-browser-check", f"--user-data-dir={profile}",
           "--force-device-scale-factor=1", f"--window-size={W},{card_height(result)}",
           f"--screenshot={png}", src.as_uri()]
    if os.name != "nt" and hasattr(os, "geteuid") and os.geteuid() == 0:
        cmd.insert(1, "--no-sandbox")                       # 리눅스 관리자 계정에서만 필요
    try:
        subprocess.run(cmd, timeout=60, capture_output=True)
    except Exception as ex:
        log.warning("이미지 캡처 실패: %s", ex)
        return None
    # Edge는 명령을 넘기고 바로 끝나는 경우가 있어, 파일 저장이 끝날 때까지 최대 30초 대기
    import time
    last = -1
    for _ in range(60):
        if png.exists():
            size = png.stat().st_size
            if size > 5000 and size == last:          # 크기가 더 안 늘면 저장 완료
                log.info("요약 이미지 생성: %s (%dKB)", png.name, size // 1024)
                return png
            last = size
        time.sleep(0.5)
    log.warning("이미지 캡처 결과 없음 (브라우저: %s)", browser)
    return None
