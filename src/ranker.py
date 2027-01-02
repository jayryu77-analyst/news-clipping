"""Top N 선정 + 요약.

1순위: Claude API (ANTHROPIC_API_KEY 있을 때) — 애널리스트 관점 중요도, 음슴체 3줄 요약
2순위: 키워드 점수 (키 없거나 API 실패 시) — 요약 없이 제목만
"""
import json
import logging
import os
import re
import time
from datetime import datetime

import requests

from .util import KST, norm_title

log = logging.getLogger("ranker")
API_URL = "https://api.anthropic.com/v1/messages"
USAGE = {"input": 0, "output": 0, "calls": 0}
PRICE = {"sonnet": (2.0, 10.0), "haiku": (0.10, 0.50), "opus": (4.0, 20.0)}   # $/1M 토큰 (입력, 출력)


def usage_summary(model: str) -> str:
    rate = next((v for k, v in PRICE.items() if k in model), PRICE["sonnet"])
    cost = USAGE["input"] / 1e6 * rate[0] + USAGE["output"] / 1e6 * rate[1]
    return (f"Claude 사용량: {USAGE['calls']}회, 입력 {USAGE['input']:,} / 출력 {USAGE['output']:,} 토큰"
            f" ≈ ${cost:.3f} (약 {cost * 1450:,.0f}원)")

PROMPT = """당신은 한국 증권사 셀사이드 애널리스트(운송·에너지·지주회사 담당)의 리서치 어시스턴트임.
아래는 지난 {hours}시간 동안 수집된 '{label}' 분야 뉴스 후보 목록임.

[선정 기준]
- 주식시장·업종 투자 판단에 미치는 영향이 큰 순서 (시장 파급력, 정책·규제 변화, 실적·M&A·지배구조 이벤트, 글로벌 이슈 연계)
- 같은 사건을 다룬 기사는 1건만 고를 것 (가장 정보가 많은 기사). 예: '조원태 한진칼 최대주주 탈환' 기사가 여러 개면 1건만
- 분야와 무관한 기사, 광고성·단순 인사·행사 기사는 제외
- 다른 증권사(미래에셋 제외) 애널리스트 리포트·목표주가·투자의견을 옮긴 기사는 제외 (예: 'iM증권 "SK, 중복상장 우려 해소"')
- 한국 기업·한국 시장 관련성이 높으면 가점, 글로벌 핵심 이슈도 포함

[중요도 점수 — 분야와 무관한 절대 기준]
- 10: 시장 전체·업종 지수에 즉각 영향 (정책 대전환, 대형 M&A, 유가·운임 급변)
- 8~9: 커버리지 기업 주가에 직접 영향 (실적, 대형 수주, 규제 확정, 지배구조 개편 결정)
- 6~7: 업종 흐름 판단에 중요한 정보
- 4~5: 참고 수준
- 1~3: 투자와 거의 무관 → 고르지 말 것
- 점수는 후하게 주지 말 것. 평범한 날은 8점 이상이 분야당 1~2건 정도

[작성 규칙]
- 모든 요약은 한국어 음슴체(~함, ~임, ~전망, ~예정 등 명사형 종결)로 작성
- 영문 기사는 한국어로 번역해 요약
- 요약은 후보의 '제목'과 '요약문'에 적힌 내용만 근거로 쓸 것. 거기 없는 수치·사실·배경은 절대 추가 금지
- [요약문 없음] 후보는 제목에서 확실히 알 수 있는 내용만 쓰고, 근거가 없으면 summary 줄 수를 줄일 것 (1~2줄 허용)
- 중요도가 비슷하면 요약문이 있는 후보를 우선
- tg_line은 35자 이내 한 줄 음슴체 (제목 반복 금지, 핵심 수치·시사점 위주)

후보 목록:
{items}

중요도 4점 이상인 기사를 최대 {n}개까지 중요도 순으로 골라 반드시 submit_picks 도구로 제출할 것.
4점 이상이 {m}개보다 적으면, 분야와 관련 있는 기사를 4점 미만이라도 더해 최소 {m}개는 채울 것 (점수는 기준대로 정직하게, 예비 후보로만 쓰임).
도구를 쓸 수 없으면 같은 구조의 JSON만 출력하고, 문자열 안의 큰따옴표는 「」로 바꿀 것.
"""


def _fmt_candidates(cands: list[dict]) -> str:
    lines = []
    for i, a in enumerate(cands):
        t = a["published"][5:16].replace("T", " ") if a["published"] else ""
        snip = f"\n     요약문: {a['snippet'][:220]}" if a.get("snippet") else " [요약문 없음]"
        lines.append(f"[{i}] ({a['source']}, {t}) {a['title']}{snip}")
    return "\n".join(lines)


PICK_TOOL = {
    "name": "submit_picks",
    "description": "선정한 기사 목록과 분야 한 줄 요약을 제출",
    "input_schema": {
        "type": "object",
        "properties": {
            "brief": {"type": "string", "description": "이 분야 오늘 핵심 한 줄 (40자 이내, 음슴체)"},
            "picks": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer", "description": "후보 번호"},
                        "score": {"type": "integer", "description": "중요도 1~10"},
                        "title_ko": {"type": "string"},
                        "summary": {"type": "array", "items": {"type": "string"},
                                    "description": "[핵심 사실, 배경·원인, 투자 시사점] 음슴체"},
                        "tg_line": {"type": "string", "description": "텔레그램용 한 줄 (35자 이내)"},
                        "tag": {"type": "string"},
                    },
                    "required": ["id", "score", "title_ko", "summary", "tg_line", "tag"],
                },
            },
        },
        "required": ["brief", "picks"],
    },
}


def _repair_json(text: str) -> dict:
    """텍스트 응답 대비용: 굽은 따옴표 정리 후 재시도."""
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        raise RuntimeError("JSON 응답 없음: " + text[:200])
    raw = m.group(0)
    for cand in (raw, raw.replace("\u201c", "\u300c").replace("\u201d", "\u300d")):
        try:
            return json.loads(cand)
        except json.JSONDecodeError:
            continue
    raise RuntimeError("JSON 해석 실패: " + raw[:200])


def _call_claude(prompt: str, model: str, api_key: str, tool: dict | None = None) -> dict:
    tool = tool or PICK_TOOL
    r = requests.post(
        API_URL,
        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01",
                 "content-type": "application/json"},
        json={"model": model, "max_tokens": 4000,
              "tools": [tool], "tool_choice": {"type": "auto"},
              "messages": [{"role": "user", "content": prompt}]},
        timeout=180,
    )
    if r.status_code != 200:
        raise RuntimeError(f"Claude API {r.status_code}: {r.text[:300]}")
    body = r.json()
    u = body.get("usage", {})
    USAGE["input"] += u.get("input_tokens", 0); USAGE["output"] += u.get("output_tokens", 0); USAGE["calls"] += 1
    blocks = body.get("content", [])
    for b in blocks:
        if b.get("type") == "tool_use" and isinstance(b.get("input"), dict):
            return b["input"]                       # 이미 파싱된 dict → 따옴표 문제 없음
    return _repair_json("".join(b.get("text", "") for b in blocks))


NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _nums(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in NUM_RE.findall(text or "")}


def _grounded(line: str, source_text: str) -> bool:
    """요약 줄의 숫자가 모두 원문(제목+요약문)에 있으면 True."""
    src = _nums(source_text)
    return all(n in src for n in _nums(line))


def _score(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 5


def _clean_picks(res: dict) -> list[dict]:
    """Claude 답의 picks를 기사 목록(dict)으로 정리. 가끔 목록 대신 글자로 오는 경우를 풀어 봄.
    쓸 수 있는 기사가 하나도 없으면 오류 → 다시 물어봄."""
    picks = res.get("picks")
    if isinstance(picks, str):                      # 목록이 통째로 글자로 온 경우
        try:
            picks = json.loads(picks)
        except json.JSONDecodeError:
            raise RuntimeError(f"picks가 목록이 아님: {picks[:80]!r}") from None
    if not isinstance(picks, list):
        raise RuntimeError(f"picks가 목록이 아님: {type(picks).__name__}")
    out = []
    for p in picks:
        if isinstance(p, str):                      # 기사 하나하나가 글자로 온 경우
            try:
                p = json.loads(p)
            except json.JSONDecodeError:
                continue
        if isinstance(p, dict):
            out.append(p)
    if len(out) < len(picks):
        log.warning("  형식이 어긋난 기사 %d건 제외", len(picks) - len(out))
    if not out:
        raise RuntimeError("쓸 수 있는 기사가 없는 답")
    return out


CLAUDE_TRIES = 3          # 형식이 어긋나거나 일시 오류면 이만큼까지 물어봄


def _ask_picks(prompt: str, model: str, key: str) -> tuple[dict, list[dict]]:
    start = time.time()
    for i in range(1, CLAUDE_TRIES + 1):
        try:
            res = _call_claude(prompt, model, key)
            return res, _clean_picks(res)
        except Exception as e:
            # 키 오류·잔액 부족 등은 다시 물어도 같으므로 바로 중단 (429와 5xx만 재시도)
            fatal = re.match(r"Claude API 4(?!29)\d\d", str(e))
            too_long = time.time() - start > 150        # 응답이 너무 느린 날 전체 제한 20분을 넘기지 않게
            if fatal or too_long or i == CLAUDE_TRIES:
                raise
            log.warning("  Claude 답을 못 씀 (%d/%d) → 다시 물어봄: %s", i, CLAUDE_TRIES, str(e)[:150])
            time.sleep(5 * i)


def rank_with_claude(cat: dict, cands: list[dict], n: int, hours: int, model: str, key: str, m: int = 5):
    """(brief, picks(4점 이상), reserves(4점 미만 예비)) 반환."""
    prompt = PROMPT.format(hours=hours, label=cat["label"], items=_fmt_candidates(cands), n=n, m=m)
    res, raw_picks = _ask_picks(prompt, model, key)
    picks, used = [], set()
    for p in raw_picks:
        idx = p.get("id")
        if not isinstance(idx, int) or not (0 <= idx < len(cands)) or idx in used:
            continue
        used.add(idx)
        a = dict(cands[idx])
        src_text = a["title"] + " " + a.get("snippet", "")
        summ_raw = [s.strip() for s in (p.get("summary") or []) if isinstance(s, str) and s.strip()][:3]
        summ = [s for s in summ_raw if _grounded(s, src_text)]          # 원문에 없는 숫자 든 줄 제거
        tg = (p.get("tg_line") or "").strip()
        if not tg or not _grounded(tg, src_text):
            tg = summ[0] if summ else ""
        tg = tg.rstrip(". ")
        if len(tg) > 38:                                   # 텔레그램 한 줄 길이 제한
            tg = tg[:37].rstrip() + "…"
        title_ko = (p.get("title_ko") or a["title"]).strip()
        if not _grounded(title_ko, src_text):
            title_ko = a["title"]
        if len(summ) < len(summ_raw):
            log.info("  숫자 검증으로 요약 %d줄 제거: %s", len(summ_raw) - len(summ), a["title"][:30])
        a.update({
            "score": max(1, min(10, _score(p.get("score")))),
            "title_ko": title_ko,
            "summary": summ,
            "tg_line": tg,
            "tag": (p.get("tag") or "").strip(),
            "basis": "snippet" if a.get("snippet") else "title",
        })
        picks.append(a)
    reserves = sorted([a for a in picks if a["score"] < 4], key=lambda x: -x["score"])
    picks = [a for a in picks if a["score"] >= 4]
    picks.sort(key=lambda x: -x["score"])
    return (res.get("brief") or "").strip(), picks[:n], reserves + picks[n:]


def rank_with_keywords(cat: dict, cands: list[dict], n: int):
    kws = [k.lower() for k in cat.get("priority_keywords", [])]
    now = datetime.now(KST)
    scored = []
    for a in cands:
        text = (a["title"] + " " + a.get("snippet", "")).lower()
        hits = sum(1 for k in kws if k in text)
        hours_old = 24.0
        if a["published"]:
            hours_old = (now - datetime.fromisoformat(a["published"])).total_seconds() / 3600
        recency = 2 if hours_old < 6 else 1 if hours_old < 14 else 0
        lang_bonus = 1 if a["lang"] == "ko" else 0
        title_hits = sum(1 for k in kws if k in a["title"].lower())
        score = min(8, 2 + title_hits * 2 + min(hits, 2) + recency // 2 + lang_bonus) if title_hits else 2
        b = dict(a, score=score, title_ko=a["title"], summary=[], tg_line="", tag="",
                 basis="snippet" if a.get("snippet") else "title")
        scored.append(b)
    scored.sort(key=lambda x: x["published"], reverse=True)   # 최신순
    scored.sort(key=lambda x: -x["score"])                     # 점수순(동점이면 최신 유지)
    # 같은 사건 반복 방지: 앞 12자 같은 제목은 하나만
    out, seen = [], set()
    for a in scored:
        k = norm_title(a["title"])[:12]
        if k in seen:
            continue
        seen.add(k); out.append(a)
        if len(out) == n:
            break
    return "", out


def _prescore(cat: dict, a: dict, kws: list[str]) -> float:
    """Claude에 넘길 후보를 고르는 1차 점수: 키워드 적중 + 요약문 + 국문 + 최신성."""
    text = (a["title"] + " " + a.get("snippet", "")).lower()
    hits = sum(1 for k in kws if k in text)
    hours_old = 24.0
    if a["published"]:
        hours_old = (datetime.now(KST) - datetime.fromisoformat(a["published"])).total_seconds() / 3600
    return hits * 2 + (1.5 if a.get("snippet") else 0) + (0.5 if a["lang"] == "ko" else 0) \
        + max(0.0, 2 - hours_old / 12)


def rank_category(cat: dict, cands: list[dict], cfg: dict, hours: int):
    """(brief, picks, mode, extra) 반환. mode = 'claude' | 'keyword'
    extra = {"reserves": 4점 미만 예비 기사(요약 있음), "unpicked": Claude가 안 고른 상위 후보}"""
    n = cfg.get("picks_per_category", cfg.get("max_per_category", 8))   # 중복 제거 여유분 포함
    kws = [k.lower() for k in cat.get("priority_keywords", [])]
    total = len(cands)
    limit = cfg.get("max_candidates_per_category", 60)
    ranked = sorted(cands, key=lambda a: -_prescore(cat, a, kws))
    cands, rest = ranked[:limit], ranked[limit:]
    log.info("[%s] 후보 %d건 중 관련도 상위 %d건을 선정 대상으로", cat["id"], total, len(cands))
    if not cands:
        return "", [], "none", {"reserves": [], "unpicked": []}
    m = cfg.get("min_per_category", 3) + 2
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    model = os.environ.get("CLAUDE_MODEL", "").strip() or cfg.get("claude_model", "claude-sonnet-5-5")
    if key and cfg.get("naver_ai_safe", True):
        from .pagemeta import google_only, make_ai_safe     # 네이버 제목·요약문은 Claude에 넣지 않음
        before = len(cands)
        cands = make_ai_safe(cands)
        if len(cands) < before / 2:                 # 언론사 페이지를 많이 못 연 날 → 구글 제목 기사로 채움
            cands += google_only(rest)[: limit - len(cands)]
        if not cands:
            log.error("[%s] 언론사·구글 제목을 하나도 못 얻음", cat["id"])
            return "", [], "none", {"reserves": [], "unpicked": []}
    if key:
        try:
            brief, picks, reserves = rank_with_claude(cat, cands, n, hours, model, key, m)
            if picks or reserves:
                log.info("[%s] Claude 선정 %d건 (예비 %d건)", cat["id"], len(picks), len(reserves))
                chosen = {a["url"] for a in picks + reserves}
                unpicked = [a for a in cands if a["url"] not in chosen]
                return brief, picks, "claude", {"reserves": reserves, "unpicked": unpicked}
        except Exception as e:
            log.error("[%s] Claude 실패 → 키워드 방식으로 대체: %s", cat["id"], e)
    brief, picks = rank_with_keywords(cat, cands, n)
    log.info("[%s] 키워드 선정 %d건", cat["id"], len(picks))
    chosen = {a["url"] for a in picks}
    return brief, picks, "keyword", {"reserves": [], "unpicked": [a for a in cands if a["url"] not in chosen]}
