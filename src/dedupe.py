"""같은 사건 기사 합치기 (분야를 넘어서도 적용).

1단계: 같은 기사(주소·제목)가 여러 분야에 들어가면 점수 높은 쪽 하나만 남김
2단계: Claude에게 '같은 이슈' 묶음을 물어 묶음마다 1건만 남김
       (키가 없거나 실패하면 제목 단어 겹침으로 대신 판단 — 보수적으로)
"""
import logging
import math
import os
import re

from .util import norm_title

log = logging.getLogger("dedupe")

GROUP_TOOL = {
    "name": "submit_groups",
    "description": "같은 이슈를 다룬 기사 번호 묶음을 제출",
    "input_schema": {
        "type": "object",
        "properties": {
            "groups": {
                "type": "array",
                "description": "같은 이슈 기사 번호 묶음. 기사가 2건 이상인 묶음만 포함",
                "items": {"type": "array", "items": {"type": "integer"}},
            }
        },
        "required": ["groups"],
    },
}

PROMPT = """아래는 오늘 뉴스 클리핑 후보 기사 목록임 (분야가 달라도 함께 판단).
같은 이슈를 다룬 기사들을 묶어줘. 묶음마다 1건만 독자에게 보낼 예정임.

한 묶음으로 볼 것:
- 같은 기업·인물의 같은 이슈는 세부 내용이 달라도 한 묶음
  예: '조원태 한진칼 최대주주 탈환', '조원태 재선임 찬성 80%·장외 매수', '조원태 경영권 방어 첩첩산중'
      은 모두 '한진칼 경영권 분쟁' 한 묶음
- 같은 발표·같은 수치·같은 결정을 다른 언론사가 보도한 것

따로 둘 것:
- 같은 기업이라도 이슈가 다르면 별개 (예: 대한항공 '통합 출범' / '방산 투자' / '한진칼 경영권 분쟁')
- 같은 업종·같은 테마의 다른 기업 소식 (예: SK 자사주 소각 / 이마트 자사주 소각)

submit_groups 도구로 제출. 묶을 것이 없으면 빈 목록.

후보:
{items}"""


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[0-9A-Za-z가-힣]+", text.lower()) if len(w) >= 2}


def _sim(ta: set[str], tb: set[str], idf: dict[str, float]) -> float:
    """흔한 단어(자사주·통합 등)는 가볍게, 드문 단어(조원태·한진칼 등)는 무겁게 본 겹침 비율."""
    inter = ta & tb
    if len(inter) < 2:
        return 0.0
    w = lambda ts: sum(idf.get(t, 1.0) for t in ts)
    return w(inter) / max(1e-9, min(w(ta), w(tb)))


def _best(items: list[dict]) -> dict:
    """묶음 대표: 점수 → 요약문 있음 → 최신 순."""
    return max(items, key=lambda a: (a.get("score", 0), bool(a.get("snippet")), a.get("published", "")))


def _claude_groups(pool: list[dict], model: str, key: str) -> list[list[int]]:
    from .ranker import _call_claude          # 순환 import 방지
    lines = []
    for i, a in enumerate(pool):
        s = (a.get("summary") or [""])[0]
        lines.append(f"[{i}] ({a['_cat']}) {a.get('title_ko') or a['title']}" + (f" — {s}" if s else ""))
    res = _call_claude(PROMPT.format(items="\n".join(lines)), model, key, tool=GROUP_TOOL)
    groups = []
    for g in res.get("groups", []):
        ids = sorted({i for i in g if isinstance(i, int) and 0 <= i < len(pool)})
        if len(ids) >= 2:
            groups.append(ids)
    return groups


def _heuristic_groups(pool: list[dict], threshold: float = 0.45) -> list[list[int]]:
    """키 없을 때 대체 판단. 점수 높은 기사부터 묶음 대표로 두고, 대표와 비슷할 때만 합침(연쇄 합침 방지)."""
    toks = [_tokens(a.get("title_ko") or a["title"]) for a in pool]
    df: dict[str, int] = {}
    for ts in toks:
        for t in ts:
            df[t] = df.get(t, 0) + 1
    idf = {t: math.log((1 + len(pool)) / (1 + n)) + 1 for t, n in df.items()}
    order = sorted(range(len(pool)), key=lambda i: -pool[i].get("score", 0))
    groups: list[list[int]] = []
    for i in order:
        for g in groups:
            if _sim(toks[i], toks[g[0]], idf) >= threshold:
                g.append(i)
                break
        else:
            groups.append([i])
    return [g for g in groups if len(g) >= 2]


def _drop(a: dict, reason: str, rep: str = "") -> dict:
    d = {"category": a.get("_cat") or a.get("category", ""), "title": a.get("title_ko") or a["title"],
         "url": a.get("url", ""), "source": a.get("source", ""), "score": a.get("score"), "reason": reason}
    if rep:
        d["대표"] = rep
    return d


def similar_to_any(a: dict, others: list[dict], threshold: float = 0.45) -> bool:
    """a가 others 중 하나와 같은 기사·같은 이슈로 보이면 True (보충 기사 고를 때 사용)."""
    pool = others + [a]
    if any(a.get("url") and a["url"] == o.get("url") or norm_title(a["title"]) == norm_title(o["title"]) for o in others):
        return True
    return any(len(pool) - 1 in g for g in _heuristic_groups(pool, threshold))


def merge_duplicates(cats: list[dict], cfg: dict, dropped: list | None = None) -> int:
    """cats[*]['picks'] 를 제자리에서 정리. 지운 건수 반환. dropped 목록을 주면 빠진 기사를 기록."""
    dropped = dropped if dropped is not None else []
    order = {c["id"]: k for k, c in enumerate(cats)}
    pool = []
    for c in cats:
        for a in c["picks"]:
            a["_cat"] = c["id"]
            pool.append(a)
    before = len(pool)

    # 1단계: 같은 기사 (주소 또는 정규화 제목)
    seen: set[str] = set()
    kept = []
    for a in sorted(pool, key=lambda x: (-x.get("score", 0), order[x["_cat"]])):
        keys = {a["url"], norm_title(a["title"])} - {""}
        if keys & seen:
            dropped.append(_drop(a, "같은 기사(다른 분야에 이미 있음)"))
            continue
        seen |= keys
        kept.append(a)
    pool = kept

    # 2단계: 같은 이슈 묶기
    groups, how = [], "heuristic"
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    model = os.environ.get("CLAUDE_MODEL", "").strip() or cfg.get("claude_model", "claude-sonnet-5-5")
    if key and len(pool) > 1:
        try:
            groups, how = _claude_groups(pool, model, key), "claude"
        except Exception as ex:
            log.warning("같은 이슈 묶기(Claude) 실패 → 단어 겹침으로 대체: %s", ex)
    if how == "heuristic":
        groups = _heuristic_groups(pool)
    drop = set()
    for g in groups:
        best = _best([pool[i] for i in g])
        for i in g:
            if pool[i] is not best:
                drop.add(id(pool[i]))
                dropped.append(_drop(pool[i], "같은 이슈", best.get("title_ko") or best["title"]))
                log.info("  같은 이슈 제외: %s (대표: %s)", (pool[i].get("title_ko") or pool[i]["title"])[:30],
                         (best.get("title_ko") or best["title"])[:30])
    pool = [a for a in pool if id(a) not in drop]

    keep_ids = {id(a) for a in pool}
    for c in cats:
        c["picks"] = [a for a in c["picks"] if id(a) in keep_ids]
        for a in c["picks"]:
            a.pop("_cat", None)
    removed = before - len(pool)
    log.info("중복 정리(%s): %d건 → %d건 (%d건 제외)", how, before, len(pool), removed)
    return removed
