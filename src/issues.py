"""이슈별 보기 화면(output/issues.html): 지난 클리핑(data/*.json)을 이슈별로 이어서 보여 줌.

이슈 이름과 찾는 단어는 config.json 의 "issues". 제목에 단어가 하나라도 있으면 그 이슈로 봄.
"except" 단어는 찾기 전에 제목에서 지움 (예: SK 를 찾을 때 SK하이닉스 제외).
"""
import json

from .render import fill, to_js
from .util import DATA_DIR, OUT_DIR


def matches(title: str, issue: dict) -> bool:
    t = title.lower()
    for w in issue.get("except", []):
        t = t.replace(w.lower(), " ")
    return any(w.lower() in t for w in issue["words"])


def build(cfg: dict) -> dict:
    files = sorted(DATA_DIR.glob("20??-??-??.json"))[-cfg.get("issue_days", 30):]
    items, titles = [], []
    for i, f in enumerate(files):
        for c in json.loads(f.read_text(encoding="utf-8"))["categories"]:
            for a in c["picks"]:
                row = [i, a.get("title_ko") or a["title"], a.get("url", ""), a["score"], a.get("source", "")]
                if i == len(files) - 1:
                    row.append(a.get("summary") or [])       # 요약은 가장 최근 날만 (파일 크기)
                items.append(row)
                titles.append(f"{row[1]} {a['title']}")      # 영문 기사는 원제도 함께 찾음
    issues = [{"name": x["name"], "category": x["category"],
               "items": [k for k, t in enumerate(titles) if matches(t, x)]} for x in cfg.get("issues", [])]
    return {"days": [f.stem for f in files], "cats": [[c["id"], c["label"]] for c in cfg["categories"]],
            "items": items, "issues": issues}


def write_issues(cfg: dict) -> None:
    hist = build(cfg)
    if hist["days"] and hist["issues"]:
        (OUT_DIR / "issues.html").write_text(
            fill("issues.html", cfg, {"TITLE": "Morning Clipping 이슈별 보기", "HIST": to_js(hist)}), encoding="utf-8")
