"""첫 화면 맨 위에 크게 실을 기사(1면)를 자동으로 고름. 사람이 고를 필요 없음.

1. 중요도가 front_min_score(8점)보다 낮은 날, Claude가 아니라 검색어로 점수를 매긴 날은 1면을 두지 않음
2. 점수가 같으면: 제목에 커버리지 회사가 있는 기사 → 같은 이슈로 묶인 다른 기사가 많은 기사
   → 이슈별 화면에서 따라가는 이슈의 기사 → 최신 기사
회사 이름은 config.json 의 "coverage", 이슈는 "issues"
"""
import json
import re

from .util import DATA_DIR

# 이름 바로 뒤에 글자가 붙으면 다른 회사로 봄 (LG 는 LG전자를 뜻하지 않음). 조사와 '그룹'은 허용
_TAIL = r"(?=$|[^0-9A-Za-z가-힣一-鿿]|그룹|(?:이|가|은|는|을|를|의|와|과|도|에|로)(?:$|[^0-9A-Za-z가-힣一-鿿]))"


def covered(title: str, names: list) -> bool:
    return any(re.search(r"(?<![0-9A-Za-z가-힣一-鿿])" + re.escape(n) + _TAIL, title, re.I) for n in names)


def merged_counts(date: str) -> dict:
    """대표 기사 제목 → 같은 이슈로 묶여 빠진 기사 수 (data/날짜_dropped.json)."""
    try:
        rows = json.loads((DATA_DIR / f"{date}_dropped.json").read_text(encoding="utf-8"))["dropped"]
    except (OSError, ValueError, KeyError):
        return {}
    n = {}
    for d in rows:
        if d.get("대표"):
            n[d["대표"]] = n.get(d["대표"], 0) + 1
    return n


def pick(result: dict, cfg: dict):
    """1면 기사. 없으면 None."""
    if result.get("mode") != "claude":
        return None
    items = [a for c in result["categories"] for a in c["picks"] if a["score"] >= cfg.get("front_min_score", 8)]
    if not items:
        return None
    from .issues import matches          # 순환 import 방지
    same, names = merged_counts(result["date"]), cfg.get("coverage", [])
    title = lambda a: a.get("title_ko") or a["title"]
    return max(items, key=lambda a: (a["score"], covered(title(a), names), same.get(title(a), 0),
                                    any(matches(title(a), x) for x in cfg.get("issues", [])), a.get("published") or ""))
