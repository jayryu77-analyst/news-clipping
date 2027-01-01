"""네이버 데이터를 AI(Claude)에 넣지 않기 위한 처리 (B+ 방식)

네이버 검색 API 약관(2026-09 개정)은 검색 결과를 AI 학습·답변에 쓰는 것을 제한함.
그래서 네이버는 '기사 주소 찾기'에만 쓰고, Claude에 넣는 제목·요약문은
언론사 기사 페이지가 직접 공개한 og:title / og:description 으로 바꿈.
- 구글 뉴스 제목이 이미 있으면 페이지를 열지 않음
- 언론사 페이지를 못 열거나 제목을 못 찾으면 그 기사는 Claude 후보에서 뺌
"""
import html
import logging
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import requests

log = logging.getLogger("pagemeta")
STATS = {"checked": 0, "replaced": 0, "dropped": 0, "no_snippet": 0, "fallback_runs": 0}
MIN_SUCCESS = 0.5        # 언론사 페이지 성공률이 이보다 낮으면(사이트 차단 등) 이번 분야는 구글 제목 기사 위주로 진행
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"}


def _meta(doc: str, *names: str) -> str:
    # 여는 따옴표와 같은 따옴표가 나올 때까지 읽음 (제목 속 '작은따옴표'에서 끊기지 않게)
    val = r'content=(["\'])((?:(?!\1).)+)\1'
    for n in names:
        key = rf'(?:property|name)=["\']{re.escape(n)}["\']'
        for pat in (rf'<meta[^>]+{key}[^>]*{val}', rf'<meta[^>]+{val}[^>]*{key}'):
            m = re.search(pat, doc, re.I | re.S)
            if m:
                return html.unescape(m.group(2)).strip()
    return ""


_TAIL = re.compile(r"^(.*\S)\s+([|│:\-–—])\s+([^|│]{1,30})$")
_PRESS_LIKE = re.compile(r"^\S*(신문|뉴스|일보|경제|타임즈|타임스|저널|투데이|미디어|방송|TV|news)$", re.I)


def _strip_press(title: str, url: str, site_name: str = "") -> str:
    """'… | 한국경제', '… - 서울신문' 같은 꼬리만 뗌. 언론사 이름이 아니면 제목의 일부로 보고 남김."""
    from .collector import PRESS, _press_name
    flat = lambda t: re.sub(r"\s+", "", t).lower()
    names = {flat(n) for n in (*PRESS.values(), _press_name(url), *re.split(r"[|│(]", site_name)) if n.strip()}
    for _ in range(3):                                       # '… - 산업 | 한국경제'처럼 겹친 꼬리 대비
        m = _TAIL.match(title)
        if not m:
            break
        head, sep, tail = m.groups()
        is_press = flat(tail) in names or bool(_PRESS_LIKE.match(tail))
        is_menu = sep in "|│" and len(tail) <= 20 and len(head) >= 10   # '|' 뒤 짧은 말은 사이트·메뉴 이름
        if not (is_press or is_menu):
            break
        title = head
    return title.strip()


def _decode(r: requests.Response) -> str:
    raw = r.content[:400_000]
    enc = None
    ct = r.headers.get("content-type", "")
    if "charset=" in ct.lower():
        enc = ct.lower().split("charset=")[-1].split(";")[0].strip()
    if not enc:
        m = re.search(rb'<meta[^>]+charset=["\']?([\w-]+)', raw[:5000], re.I)
        enc = m.group(1).decode() if m else "utf-8"
    try:
        return raw.decode(enc, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def fetch_meta(url: str) -> tuple[str, str]:
    """(제목, 요약) — 언론사 페이지의 공개 메타정보. 실패 시 ('', '')"""
    try:
        r = requests.get(url, headers=UA, timeout=8)
        if r.status_code != 200:
            return "", ""
        doc = _decode(r)
    except Exception:
        return "", ""
    title = _meta(doc, "og:title", "twitter:title", "title")
    if not title:
        m = re.search(r"<title[^>]*>(.*?)</title>", doc, re.I | re.S)
        title = html.unescape(m.group(1)).strip() if m else ""
    desc = _meta(doc, "og:description", "twitter:description", "description")
    title = re.sub(r"\s+", " ", title)
    title = _strip_press(title, url, _meta(doc, "og:site_name"))
    return title[:200], re.sub(r"\s+", " ", desc)[:300]


def make_ai_safe(cands: list[dict], workers: int = 8) -> list[dict]:
    """Claude에 보낼 후보에서 네이버 제목·요약문을 언론사 공개 정보로 교체. 못 바꾼 기사는 제외."""
    need = [a for a in cands if a.get("title_src") == "naver" or a.get("snip_src") == "naver"]
    if not need:
        return cands
    with ThreadPoolExecutor(workers) as ex:
        metas = list(ex.map(lambda a: fetch_meta(a["url"]), need))
    # 같은 사이트에서 똑같이 나오는 설명문은 '사이트 소개'라서 버림
    dup = Counter((urlsplit(a["url"]).netloc, d) for a, (_, d) in zip(need, metas) if d)
    STATS["checked"] += len(need)
    ok_rate = sum(1 for t, _ in metas if t) / len(need)
    if ok_rate < MIN_SUCCESS:
        STATS["fallback_runs"] += 1
        log.warning("언론사 페이지 성공률 %.0f%% < %.0f%% → 네이버 글은 넣지 않고 구글 제목 기사 위주로 진행",
                    ok_rate * 100, MIN_SUCCESS * 100)
    ok_ids, dropped, no_snip = set(), 0, 0
    for a, (t, d) in zip(need, metas):
        if a.get("title_src") == "naver":
            if not t:
                dropped += 1
                continue
            a["title"], a["title_src"] = t, "publisher"
        if a.get("snip_src") == "naver" or a.get("title_src") == "publisher":
            good = d and len(d) >= 20 and dup[(urlsplit(a["url"]).netloc, d)] < 2
            a["snippet"], a["snip_src"] = (d, "publisher") if good else ("", "")
            no_snip += 0 if good else 1
        ok_ids.add(id(a))
    STATS["replaced"] += len(need) - dropped
    STATS["dropped"] += dropped
    STATS["no_snippet"] += no_snip
    need_ids = {id(a) for a in need}
    out = [a for a in cands if id(a) in ok_ids or id(a) not in need_ids]
    log.info("네이버→언론사 정보 교체 %d건 (제목 못 찾아 제외 %d건, 요약문 없음 %d건)",
             len(need) - dropped, dropped, no_snip)
    return out


def google_only(cands: list[dict]) -> list[dict]:
    """구글 제목이 있는 기사만. 네이버 요약문은 비움 (언론사 페이지를 많이 못 열었을 때 후보 보충용)."""
    out = [a for a in cands if a.get("title_src") == "google"]
    for a in out:
        if a.get("snip_src") == "naver":
            a["snippet"], a["snip_src"] = "", ""
    return out
