"""대시보드 HTML 생성 (파일 하나에 데이터·디자인 모두 포함, 더블클릭으로 열림).

화면 두 개: 오늘 기사(templates/dashboard.html), 이슈별 보기(templates/issues.html → src/issues.py)
두 화면이 함께 쓰는 색·글자는 templates/base.css, 동작은 templates/base.js
"""
import html
import json
import logging
import re

from . import front
from .util import DATA_DIR, OUT_DIR, ROOT

TPL_DIR = ROOT / "templates"
MARK = "<!-- nc-design-4 -->"          # 디자인을 바꾼 뒤 예전 날짜 화면도 한 번 다시 그리려면 숫자를 올림
log = logging.getLogger("render")


def to_js(obj) -> str:
    """<script> 안에 그대로 넣어도 안전한 JSON."""
    return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c")


def fill(name: str, cfg: dict, values: dict) -> str:
    """templates/<name> 의 __이름__ 자리를 한 번에 채움 (기사 속 글자가 자리 이름과 같아도 안전)."""
    channel = cfg.get("channel_footer", "")
    values = {
        "BASE_CSS": (TPL_DIR / "base.css").read_text(encoding="utf-8"),
        "BASE_JS": (TPL_DIR / "base.js").read_text(encoding="utf-8"),
        "AUTHOR": html.escape(cfg.get("author_header", "")),
        "CHANNEL": f'<a href="https://{html.escape(channel)}" target="_blank" rel="noopener">{html.escape(channel)}</a>' if channel else "",
        "DISCLAIMER": html.escape(cfg.get("disclaimer", "")),
        **values,
    }
    page = (TPL_DIR / name).read_text(encoding="utf-8")
    return re.sub(r"__([A-Z_]+?)__", lambda m: values.get(m[1], m[0]), page) + MARK + "\n"


def render(result: dict, cfg: dict, archive: list) -> str:
    # 요약이 있으면 기사 소개글(snippet)은 화면에 쓰지 않으므로 페이지에 넣지 않음
    slim = lambda a: {k: v for k, v in a.items() if k != "snippet" or not a.get("summary")}
    result = dict(result, categories=[dict(c, picks=[slim(a) for a in c["picks"]]) for c in result["categories"]])
    lead = front.pick(result, cfg)
    result["front"] = lead["url"] if lead else None
    return fill("dashboard.html", cfg, {
        "TITLE": html.escape(f"Morning Clipping {result['date']}"),
        "DATA": to_js(result), "ARCHIVE": to_js(archive)})


def redraw_old(cfg: dict, archive: list, today: str) -> int:
    """예전 디자인으로 남은 지난 날짜 화면을 data/*.json 으로 다시 그림. 이미 새 디자인이면 건드리지 않음."""
    n = 0
    for d in archive:
        page, src = OUT_DIR / f"{d}.html", DATA_DIR / f"{d}.json"
        if d == today or not src.exists() or MARK in page.read_text(encoding="utf-8"):
            continue
        page.write_text(render(json.loads(src.read_text(encoding="utf-8")), cfg, archive), encoding="utf-8")
        n += 1
    return n


def write_dashboard(result: dict, cfg: dict):
    OUT_DIR.mkdir(exist_ok=True)
    dated = {p.stem for p in OUT_DIR.glob("20??-??-??.html")}
    archive = sorted(dated | {result["date"]}, reverse=True)[:60]
    page = render(result, cfg, archive)
    path = OUT_DIR / f"{result['date']}.html"
    path.write_text(page, encoding="utf-8")
    (OUT_DIR / "index.html").write_text(page, encoding="utf-8")   # 항상 최신본
    # 텔레그램 첨부용: 다른 날짜 링크 없이 오늘 것만 (단독 파일로 열려도 깨지지 않게)
    (OUT_DIR / f"share_{result['date']}.html").write_text(render(result, cfg, [result["date"]]), encoding="utf-8")
    # 아래 둘은 실패해도 오늘 화면과 텔레그램 전송에는 영향 없게
    try:
        from .issues import write_issues
        write_issues(cfg)
        n = redraw_old(cfg, archive, result["date"])
        if n:
            log.info("지난 날짜 화면 %d개를 새 디자인으로 다시 그림", n)
    except Exception as ex:
        log.warning("이슈별 화면 만들기 실패 (오늘 화면은 정상): %s", ex)
    return path
