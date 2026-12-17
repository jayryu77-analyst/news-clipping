"""Telegraph(telegra.ph) 페이지 발행 → 텔레그램 안에서 '인스턴트 뷰'로 바로 열림.

- 가입·비밀키 필요 없음: 실행할 때마다 익명 계정을 만들어 페이지 1개 발행
- (선택) GitHub Secrets에 TELEGRAPH_TOKEN 을 넣으면 같은 계정으로 계속 발행
- 실패하면 빈 문자열 반환 → 기존 대시보드 링크만 보냄 (클리핑 전송에는 영향 없음)
"""
import json
import logging
import os

import requests

log = logging.getLogger("telegraph")
API = "https://api.telegra.ph"


def _stars(score: int) -> str:
    k = max(1, min(5, round(score / 2)))
    return "★" * k + "☆" * (5 - k)


def _token(cfg: dict) -> str:
    tok = os.environ.get("TELEGRAPH_TOKEN", "").strip()
    if tok:
        return tok
    r = requests.post(f"{API}/createAccount", data={
        "short_name": "RYU_THE",
        "author_name": cfg.get("author_header", ""),
        "author_url": "https://" + cfg.get("channel_footer", "").replace("https://", ""),
    }, timeout=15)
    r.raise_for_status()
    return r.json()["result"]["access_token"]


def _nodes(result: dict, cfg: dict) -> list:
    """Telegraph 본문 구조: 분야(h3) → 기사 제목(h4) / 출처·중요도·원문 링크 / 요약."""
    out = []
    briefs = [f"{c['icon']} {c['brief']}" for c in result["categories"] if c.get("brief")]
    if briefs:
        out.append({"tag": "h4", "children": ["오늘의 핵심"]})
        out.append({"tag": "blockquote", "children": [x for b in briefs for x in (b, {"tag": "br"})][:-1]})

    for c in result["categories"]:
        if not c["picks"]:
            continue
        out.append({"tag": "hr"})
        out.append({"tag": "h3", "children": [f"{c['icon']} {c['label']} · {len(c['picks'])}건"]})
        for i, a in enumerate(c["picks"]):
            title = a.get("title_ko") or a["title"]
            hot = " 🔥" if a.get("score", 0) >= 8 else ""
            out.append({"tag": "h4", "children": [f"{i+1}. {title}{hot}"]})
            meta = [x for x in [a.get("source", ""), _stars(a.get("score", 5)),
                                ("#" + a["tag"].replace(" ", "_")) if a.get("tag") else ""] if x]
            line = [{"tag": "i", "children": [" · ".join(meta) + "  "]}]
            if a.get("url", "").startswith("http"):
                line.append({"tag": "a", "attrs": {"href": a["url"]}, "children": ["원문 보기 ↗"]})
            out.append({"tag": "p", "children": line})
            summ = a.get("summary") or []
            if summ:
                out.append({"tag": "ul", "children": [{"tag": "li", "children": [s]} for s in summ]})
            elif a.get("snippet"):
                out.append({"tag": "p", "children": [a["snippet"][:200]]})

    out.append({"tag": "hr"})
    out.append({"tag": "p", "children": [{"tag": "i", "children": [
        f"수집 {result.get('collected', 0)}건 → "
        f"{sum(len(c['picks']) for c in result['categories'])}건 선정"]}]})
    ch = cfg.get("channel_footer", "")
    if ch:
        out.append({"tag": "p", "children": [{"tag": "a", "attrs": {"href": "https://" + ch.replace("https://", "")},
                                               "children": [ch]}]})
    d = (cfg.get("disclaimer") or "").strip()
    if d:
        out.append({"tag": "p", "children": [{"tag": "i", "children": ["※ " + d]}]})
    return out


def publish(result: dict, cfg: dict) -> str:
    """페이지 발행 후 주소(https://telegra.ph/...) 반환. 실패 시 ''."""
    try:
        r = requests.post(f"{API}/createPage", data={
            "access_token": _token(cfg),
            "title": f"{result['date_label']} 아침 뉴스 클리핑",
            "author_name": cfg.get("author_header", ""),
            "author_url": "https://" + cfg.get("channel_footer", "").replace("https://", ""),
            "content": json.dumps(_nodes(result, cfg), ensure_ascii=False),
        }, timeout=20)
        r.raise_for_status()
        body = r.json()
        if not body.get("ok"):
            raise RuntimeError(body.get("error"))
        url = body["result"]["url"]
        log.info("Telegraph 발행: %s", url)
        return url
    except Exception as ex:          # 실패해도 클리핑은 계속
        log.warning("Telegraph 발행 실패 → 대시보드 링크만 사용: %s", ex)
        return ""
