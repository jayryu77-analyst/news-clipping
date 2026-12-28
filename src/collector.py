"""뉴스 수집: Google News RSS (국문·영문, API 키 불필요)."""
import html
import logging
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import quote

import requests

from .util import KST, norm_title

log = logging.getLogger("collector")

GN_KO = "https://news.google.com/rss/search?q={q}+when:{d}d&hl=ko&gl=KR&ceid=KR:ko"
GN_EN = "https://news.google.com/rss/search?q={q}+when:{d}d&hl=en-US&gl=US&ceid=US:en"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) NewsClipping/2.0"}


def _clean(text: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def parse_rss(xml_text: str, lang: str, query: str) -> list[dict]:
    """RSS XML -> 기사 dict 리스트."""
    items = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        log.warning("RSS 파싱 실패(%s): %s", query, e)
        return items
    for it in root.iter("item"):
        title = _clean(it.findtext("title", ""))
        link = (it.findtext("link", "") or "").strip()
        src_el = it.find("source")
        source = _clean(src_el.text) if src_el is not None and src_el.text else ""
        # Google News 제목 끝의 ' - 언론사' 제거
        if source and title.endswith(f" - {source}"):
            title = title[: -len(source) - 3].strip()
        try:
            pub = parsedate_to_datetime(it.findtext("pubDate", "")).astimezone(KST)
        except Exception:
            pub = None
        desc = _clean(it.findtext("description", ""))
        if desc.startswith(title):          # GN 설명은 대부분 제목 반복 → 의미 없으면 비움
            desc = ""
        if title and link:
            items.append({
                "title": title, "url": link, "source": source, "lang": lang,
                "published": pub.isoformat() if pub else "", "snippet": desc[:300],
                "query": query,
            })
    return items


def fetch(url: str, retries: int = 2) -> str:
    for i in range(retries + 1):
        try:
            r = requests.get(url, headers=UA, timeout=12)
            if r.status_code == 200:
                return r.text
            log.warning("HTTP %s: %s", r.status_code, url[:90])
            if r.status_code == 429:          # 요청 과다 → 길게 쉬고 재시도
                time.sleep(8 * (i + 1))
                continue
        except requests.RequestException as e:
            log.warning("요청 실패(%d/%d): %s", i + 1, retries + 1, e)
        time.sleep(1.5 * (i + 1))
    return ""


# ── 네이버 뉴스 검색 API: 기사 첫 부분 요약문(description) + 원문 주소 제공 ──
NAVER_URL = "https://openapi.naver.com/v1/search/news.json"
PRESS = {
    "hankyung.com": "한국경제", "mk.co.kr": "매일경제", "yna.co.kr": "연합뉴스", "edaily.co.kr": "이데일리",
    "sedaily.com": "서울경제", "mt.co.kr": "머니투데이", "news1.kr": "뉴스1", "newsis.com": "뉴시스",
    "chosun.com": "조선일보", "biz.chosun.com": "조선비즈", "joongang.co.kr": "중앙일보", "donga.com": "동아일보",
    "hani.co.kr": "한겨레", "khan.co.kr": "경향신문", "fnnews.com": "파이낸셜뉴스", "asiae.co.kr": "아시아경제",
    "etoday.co.kr": "이투데이", "heraldcorp.com": "헤럴드경제", "einfomax.co.kr": "연합인포맥스",
    "inews24.com": "아이뉴스24", "ajunews.com": "아주경제", "newspim.com": "뉴스핌", "dt.co.kr": "디지털타임스",
    "etnews.com": "전자신문", "businesspost.co.kr": "비즈니스포스트", "thebell.co.kr": "더벨",
    "ekn.kr": "에너지경제", "haesanews.com": "해사신문", "ksg.co.kr": "코리아쉬핑가제트",
    "cargonews.co.kr": "카고뉴스", "wowtv.co.kr": "한국경제TV", "seoul.co.kr": "서울신문",
    "dailian.co.kr": "데일리안", "g-enews.com": "글로벌이코노믹", "bizwatch.co.kr": "비즈니스워치",
    "ceoscoredaily.com": "CEO스코어데일리", "newsway.co.kr": "뉴스웨이", "dealsite.co.kr": "딜사이트",
    "nocutnews.co.kr": "노컷뉴스", "ytn.co.kr": "YTN", "sbs.co.kr": "SBS", "kbs.co.kr": "KBS",
    "mbc.co.kr": "MBC", "news.tf.co.kr": "더팩트", "tf.co.kr": "더팩트", "e2news.com": "이투뉴스",
    "energy-news.co.kr": "에너지신문", "electimes.com": "전기신문", "kookje.co.kr": "국제신문",
    "busan.com": "부산일보", "mtn.co.kr": "MTN", "infostock.co.kr": "인포스탁",
    "ddaily.co.kr": "디지털데일리", "tvchosun.com": "TV조선", "boannews.com": "보안뉴스",
    "hankookilbo.com": "한국일보", "financialpost.co.kr": "파이낸셜포스트", "thebigdata.co.kr": "빅데이터뉴스",
    "gukjenews.com": "국제뉴스", "enewstoday.co.kr": "이뉴스투데이", "bizhankook.com": "비즈한국",
    "topstarnews.net": "톱스타뉴스", "kukinews.com": "쿠키뉴스", "segye.com": "세계일보",
    "munhwa.com": "문화일보", "kmib.co.kr": "국민일보", "pinpointnews.co.kr": "핀포인트뉴스",
    "marketnews.co.kr": "마켓뉴스", "smartfn.co.kr": "스마트에프엔", "theguru.co.kr": "더구루",
    "shippingnewsnet.com": "쉬핑뉴스넷", "mydaily.co.kr": "마이데일리", "seoulfn.com": "서울파이낸스",
    "greened.kr": "녹색경제신문", "newsworks.co.kr": "뉴스웍스", "joongang.co.kr": "중앙일보",
    "sisajournal-e.com": "시사저널e", "sisajournal.com": "시사저널", "hellot.net": "헬로티",
    "ebn.co.kr": "EBN", "metroseoul.co.kr": "메트로신문", "breaknews.com": "브레이크뉴스", "airtimes.co.kr": "에어타임즈", "gasnews.com": "가스신문",
}
_naver_status = {"ok": 0, "fail": 0, "warned": False}


def _press_name(url: str) -> str:
    host = re.sub(r"^https?://(www\.|m\.)?", "", url).split("/")[0].lower()
    for dom, name in PRESS.items():
        if host == dom or host.endswith("." + dom):
            return name
    return host


def clean_url(url: str) -> str:
    """utm_* 등 추적용 꼬리 제거."""
    from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
    try:
        sp = urlsplit(url)
        q = [(k, v) for k, v in parse_qsl(sp.query, keep_blank_values=True)
             if not k.lower().startswith(("utm_", "fbclid", "gclid"))]
        return urlunsplit((sp.scheme, sp.netloc, sp.path, urlencode(q), ""))
    except Exception:
        return url


# ── 네이버 검색 API 정책 변경 (2027-01-25 시행) ─────────────────────────
# display 최대 100→20, start 최대 1000→181, sort=date(최신순) 폐지, 뉴스 복합 불린 중단, 하루 5,000회.
# 시행일부터 자동으로 새 방식: 20건씩 NAVER_PAGES 쪽을 관련도순으로 받아 24시간 필터는 그대로 적용
NAVER_POLICY_DATE = datetime(2027, 1, 25, tzinfo=KST)
NAVER_PAGES = 3          # 새 방식에서 검색어당 쪽 수 (20건×3=60건, 하루 약 40검색어×3=120회)


def _naver_new_policy() -> bool:
    forced = os.environ.get("NAVER_POLICY", "").strip()     # 시험용: NAVER_POLICY=new / old
    if forced in ("new", "old"):
        return forced == "new"
    return datetime.now(KST) >= NAVER_POLICY_DATE


def fetch_naver(query: str, display: int = 30) -> list[dict]:
    """정책 변경 전: 최신순 30건 1회. 변경 후: 관련도순 20건 × NAVER_PAGES쪽."""
    if not _naver_new_policy():
        return _fetch_naver_page(query, {"display": display, "sort": "date"})
    out, seen = [], set()
    for page in range(NAVER_PAGES):
        items = _fetch_naver_page(query, {"display": 20, "start": 1 + 20 * page})
        for a in items:
            if a["url"] not in seen:
                seen.add(a["url"]); out.append(a)
        if len(items) < 20:
            break
    return out


def _fetch_naver_page(query: str, params: dict) -> list[dict]:
    cid = os.environ.get("NAVER_CLIENT_ID", "").strip()
    sec = os.environ.get("NAVER_CLIENT_SECRET", "").strip()
    if not cid or not sec:
        return []
    try:
        r = requests.get(NAVER_URL, params={"query": query, **params},
                         headers={"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": sec}, timeout=10)
    except requests.RequestException as e:
        _naver_status["fail"] += 1
        log.warning("네이버 요청 실패(%s): %s", query, e)
        return []
    if r.status_code != 200:
        _naver_status["fail"] += 1
        if not _naver_status["warned"]:
            _naver_status["warned"] = True
            hint = " → 키가 틀렸거나 만료됨 (developers.naver.com 확인)" if r.status_code in (401, 403) else ""
            log.error("네이버 API 오류 %s%s: %s", r.status_code, hint, r.text[:150])
        return []
    _naver_status["ok"] += 1
    out = []
    for it in r.json().get("items", []):
        url = clean_url(it.get("originallink") or it.get("link") or "")
        title = _clean(it.get("title", ""))
        try:
            pub = parsedate_to_datetime(it.get("pubDate", "")).astimezone(KST).isoformat()
        except Exception:
            pub = ""
        if title and url:
            out.append({"title": title, "url": url, "source": _press_name(url), "lang": "ko",
                        "published": pub, "snippet": _clean(it.get("description", ""))[:300],
                        "query": query, "via": "naver"})
    return out


# ── 타 증권사 리서치(애널리스트 리포트 인용) 기사 제외 ──────────────────
# 미래에셋은 제외 대상 아님. 증권사 이름이 '회사 뉴스'로 나오는 기사(합병·인사 등)는 남기고,
# 이름 뒤에 바로 인용("…")이 붙거나 리포트 표현이 같이 있을 때만 뺌
BROKERS = ["iM증권", "아이엠증권", "하이투자증권", "KB증권", "NH투자증권", "삼성증권", "한국투자증권", "한투증권",
           "키움증권", "신한투자증권", "신한금융투자", "하나증권", "대신증권", "메리츠증권", "유안타증권", "교보증권",
           "현대차증권", "한화투자증권", "SK증권", "LS증권", "이베스트투자증권", "DB금융투자", "DB증권", "유진투자증권",
           "IBK투자증권", "BNK투자증권", "다올투자증권", "신영증권", "부국증권", "상상인증권", "한양증권", "케이프투자증권",
           "리딩투자증권", "흥국증권", "카카오페이증권", "토스증권", "한국IR협의회", "한국기업평가", "나이스신용평가",
           "골드만삭스", "모건스탠리", "JP모건", "씨티증권", "맥쿼리", "노무라", "UBS", "CLSA", "HSBC", "BofA",
           "Goldman Sachs", "Morgan Stanley", "J.P. Morgan", "JPMorgan", "Jefferies", "Bernstein", "Citi"]
RESEARCH_CUE = re.compile(r"목표주가|목표가|투자의견|리포트|보고서|연구원|애널리스트|커버리지|매수\s*(유지|제시)|"
                          r"price target|analyst|downgrade|upgrade|overweight|underweight|initiat", re.I)
_BROKER_RE = re.compile("|".join(re.escape(b) for b in sorted(BROKERS, key=len, reverse=True)), re.I)


def is_broker_research(a: dict) -> bool:
    """타 증권사 리서치를 옮긴 기사면 True. 예: 'iM증권 "SK, 중복상장 우려 해소"', 'KB증권, 대한항공 목표가 상향'"""
    t = a.get("title", "")
    m = _BROKER_RE.search(t)
    if not m:
        return False
    after = t[m.end():m.end() + 3]
    if re.match(r"\s*[,·]?\s*[\"'“‘「]", after) or t.lstrip().startswith(("[" + m.group(0), m.group(0) + " \"")):
        return True
    return bool(RESEARCH_CUE.search(t) or RESEARCH_CUE.search(a.get("snippet", "")[:120]))


def collect_category(cat: dict, lookback_hours: int) -> list[dict]:
    days = max(1, round(lookback_hours / 24))
    since = datetime.now(KST) - timedelta(hours=lookback_hours)
    raw: list[dict] = []
    for q in cat.get("queries_ko", []):
        raw += fetch_naver(q)
        raw += parse_rss(fetch(GN_KO.format(q=quote(q), d=days)), "ko", q)
        time.sleep(1.0)
    for q in cat.get("queries_en", []):
        raw += parse_rss(fetch(GN_EN.format(q=quote(q), d=days)), "en", q)
        time.sleep(1.0)

    # 기간 필터 + 중복 제거. 같은 기사면 요약문(snippet) 있는 쪽 정보를 살림
    by_key: dict[str, dict] = {}
    seen_url: dict[str, str] = {}
    for a in sorted(raw, key=lambda x: x["published"], reverse=True):
        if a["published"] and datetime.fromisoformat(a["published"]) < since:
            continue
        key = norm_title(a["title"]) or a["url"]
        key = seen_url.get(a["url"], key)
        src = "naver" if a.get("via") == "naver" else "google"
        if key in by_key:
            old = by_key[key]
            if a.get("snippet") and not old.get("snippet"):
                old["snippet"], old["snip_src"] = a["snippet"], src
            if src == "naver":                       # 네이버 쪽은 원문 직링크
                old["url"], old["source"] = a["url"], a["source"] or old["source"]
            elif old.get("title_src") == "naver":    # 구글 제목이 있으면 그쪽 제목을 씀
                old["title"], old["title_src"] = a["title"], "google"
            continue
        a["title_src"] = src                         # 제목·요약문 출처 (네이버 데이터 AI 미입력용)
        a["snip_src"] = src if a.get("snippet") else ""
        a["category"] = cat["id"]
        by_key[key] = a
        seen_url[a["url"]] = key
    out = list(by_key.values())
    broker = [a for a in out if is_broker_research(a)]
    if broker:
        out = [a for a in out if not is_broker_research(a)]
        log.info("[%s] 타 증권사 리서치 기사 %d건 제외", cat["id"], len(broker))
    with_snip = sum(1 for a in out if a.get("snippet"))
    log.info("[%s] 수집 %d건 → 중복제거 %d건 (요약문 있음 %d건)", cat["id"], len(raw), len(out), with_snip)
    return out


def naver_summary() -> str:
    s = _naver_status
    if s["ok"] == 0 and s["fail"] == 0:
        return "네이버: 키 없음(미사용)"
    return f"네이버: 성공 {s['ok']}회 / 실패 {s['fail']}회"
