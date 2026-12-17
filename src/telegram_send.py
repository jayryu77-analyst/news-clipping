"""텔레그램 전송: HTML 모드 (제목에 원문 링크 내장, 특수문자 이스케이프 문제 없음)."""
import html
import json
import re
import logging
import os
import time

import requests

log = logging.getLogger("telegram")
LIMIT = 4000
NUM = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣"]


def e(s: str) -> str:
    return html.escape(s or "", quote=False)


LINE = "━━━━━━━━━━"
SHORT_LINE = "────────"


def _stars(score: int) -> str:
    k = max(1, min(5, round(score / 2)))
    return "★" * k + "☆" * (5 - k)


def _article_card(i: int, a: dict) -> str:
    """카드형: 번호·제목(원문 링크) / 출처·중요도·태그 / 인용 블록 요약."""
    title = a.get("title_ko") or a["title"]
    hot = " 🔥" if a.get("score", 0) >= 8 else ""
    num = NUM[i] if i < len(NUM) else f"{i+1}."
    lines = [f"{num} <b>{e(title)}</b>{hot}"]
    meta = [e(a["source"])] if a.get("source") else []
    meta.append(_stars(a.get("score", 5)))
    if a.get("tag"):
        meta.append("#" + e(a["tag"].replace(" ", "_")))
    lines.append("<i>" + " · ".join(meta) + "</i>" + _src_link(a))
    summ = a.get("summary") or []
    if summ:
        body = [f"▪️ {e(x)}" for x in summ[:-1]] + [f"💡 <b>{e(summ[-1])}</b>"] if len(summ) > 1 \
            else [f"▪️ {e(summ[0])}"]
        lines.append("<blockquote>" + "\n".join(body) + "</blockquote>")
    elif a.get("snippet"):
        snip = a["snippet"][:110] + ("…" if len(a["snippet"]) > 110 else "")
        lines.append(f"<blockquote>{e(snip)}</blockquote>")
    return "\n".join(lines)


def _src_link(a: dict) -> str:
    """제목과 분리한 원문 링크 (텔레그램은 링크 색을 바꿀 수 없어 제목은 일반 글씨로 둠)."""
    url = a.get("url", "")
    return f"  <a href=\"{html.escape(url)}\">원문↗</a>" if url.startswith("http") else ""


def _article_compact(i: int, a: dict) -> str:
    title = a.get("title_ko") or a["title"]
    num = NUM[i] if i < len(NUM) else f"{i+1}."
    line = f"{num} <a href=\"{html.escape(a['url'])}\">{e(title)}</a>"
    if a.get("source"):
        line += f" <i>({e(a['source'])})</i>"
    if a.get("tg_line"):
        line += f"\n   └ {e(a['tg_line'])}"
    return line


def _article_brief(i: int, a: dict) -> str:
    """간결형: '1. 제목(링크) 🔥' + 회색 기울임 한 줄(요약 · 언론사)."""
    title = a.get("title_ko") or a["title"]
    hot = " 🔥" if a.get("score", 0) >= 8 else ""
    sub = " · ".join(x for x in [a.get("tg_line", ""), a.get("source", "")] if x)
    line = f"{i+1}. <b>{e(title)}</b>{hot}{_src_link(a)}"
    if sub:
        line += f"\n<i>    └ {e(sub)}</i>"
    return line


def disclaimer_lines(cfg: dict) -> list[str]:
    """게시물 맨 아래 안내문구(공시·뉴스 기반). config 'disclaimer'가 비면 생략."""
    d = (cfg.get("disclaimer") or "").strip()
    return [f"<i>※ {e(d)}</i>"] if d else []          # 빈 줄 없이 채널 주소 바로 아래(덜 눈에 띄게)


def _article_teaser(i: int, a: dict, layout: str = "list") -> str:
    """요약형 기사 한 건.
    list : '1. 제목 🔥' / 회색 요약 · 원문↗   (기사 사이 빈 줄)
    quote: 같은 내용을 인용 박스로 감싸 카드처럼 보이게
    """
    title = a.get("title_ko") or a["title"]
    hot = " 🔥" if a.get("score", 0) >= 8 else ""
    url = a.get("url", "")
    link = f"<a href=\"{html.escape(url)}\">원문↗</a>" if url.startswith("http") else ""
    sub = f"<i>{e(a['tg_line'])}</i>" if a.get("tg_line") else ""
    second = "  ".join(x for x in [sub, link] if x)
    if layout == "quote":
        body = f"<b>{e(title)}</b>{hot}" + (f"\n{second}" if second else "")
        return f"<blockquote>{body}</blockquote>"
    return f"<b>{i + 1}. {e(title)}</b>{hot}" + (f"\n{second}" if second else "")


def build_teaser(result: dict, cfg: dict, iv_url: str = "") -> list[str]:
    """짧은 요약형: 분야별 상위 N건 + '더 보기'로 대시보드 유도. 보통 메시지 1개."""
    n = cfg.get("tg_teaser_per_category", 3)
    layout = cfg.get("tg_teaser_layout", "list")
    dash = dashboard_link(result, cfg)
    total = sum(len(c["picks"]) for c in result["categories"])
    shown = sum(min(n, len(c["picks"])) for c in result["categories"])
    out = [f"<b>{e(cfg['author_header'])}</b>",
           f"📰 <b>{e(result['date_label'])} 아침 뉴스 클리핑</b>"]
    briefs = [f"{c['icon']} {e(c['brief'])}" for c in result["categories"] if c.get("brief")]
    if briefs:
        out += ["", "📌 <b>오늘의 핵심</b>", "<blockquote>" + "\n".join(briefs) + "</blockquote>"]
    gap = "" if layout == "quote" else "\n"            # list: 기사 사이 빈 줄 / quote: 박스가 간격 역할
    for c in result["categories"]:
        if not c["picks"]:
            continue
        out += ["", f"{c['icon']} <b>{e(c['label'])}</b>", SHORT_LINE]
        items = [_article_teaser(i, a, layout) for i, a in enumerate(c["picks"][:n])]
        out.append(("\n" + gap).join(items) if layout == "quote" else ("\n\n").join(items))
        more = len(c["picks"]) - n
        if dash:
            label = f"➕ {more}건 더 · 3줄 요약 보기 ›" if more > 0 else "📝 3줄 요약 보기 ›"
            out += ["", f"<a href=\"{html.escape(dash)}#col-{c['id']}\">{label}</a>"]
    out += ["", LINE]
    lead = f"나머지 {total - shown}건과" if total > shown else f"전체 {total}건과"
    lure = [f"👉 <b>{lead} 기사별 3줄 요약(사실·배경·시사점)은 대시보드에서</b>"]
    links = []
    if dash:
        links.append(f"📊 <a href=\"{html.escape(dash)}\">대시보드(웹)</a>")
    if iv_url:
        links.append(f"⚡ <a href=\"{html.escape(iv_url)}\">텔레그램에서 바로 보기</a>")
    if links:
        lure.append("\n".join(links))
    out += lure + ["", e(cfg["channel_footer"])] + disclaimer_lines(cfg)
    msg = "\n".join(out)
    if vlen(msg) <= LIMIT:
        return [msg]
    return build_messages(result, dict(cfg, tg_style="brief"), iv_url=iv_url)   # 너무 길면 기존 방식


def dashboard_link(result: dict, cfg: dict) -> str:
    """그날 날짜 페이지 주소 (지난 메시지를 눌러도 그날 클리핑이 열림)."""
    base = (cfg.get("dashboard_url") or "").strip()
    if not base:
        return ""
    return base.rstrip("/") + f"/{result['date']}.html"


def vlen(t: str) -> int:
    """텔레그램 글자 수 기준: 태그·링크 주소는 빼고 보이는 글자만."""
    return len(html.unescape(re.sub(r"<[^>]+>", "", t)))


def build_messages(result: dict, cfg: dict, iv_url: str = "") -> list[str]:
    """style=teaser(기본): 요약형 / card: 카드형 / brief / compact. 4000자 넘으면 분할."""
    style = cfg.get("tg_style", "teaser")
    if style == "teaser":
        return build_teaser(result, cfg, iv_url)
    total = sum(len(c["picks"]) for c in result["categories"])
    dash = dashboard_link(result, cfg)
    head = (f"<b>{e(cfg['author_header'])}</b>\n"
            f"📰 <b>{e(result['date_label'])} 아침 뉴스 클리핑</b>\n")
    links = []
    if dash:
        links.append(f"📊 <b><a href=\"{html.escape(dash)}\">대시보드(웹)로 보기</a></b>")
    if iv_url:
        links.append(f"⚡ <a href=\"{html.escape(iv_url)}\">텔레그램에서 바로 보기</a>")
    if links:
        head += "\n<blockquote>" + "\n".join(links) + "</blockquote>\n"
    if style in ("card", "brief"):
        briefs = [f"{c['icon']} {e(c['brief'])}" for c in result["categories"] if c.get("brief")]
        if briefs:
            head += "\n<b>오늘의 핵심</b>\n<blockquote>" + "\n".join(briefs) + "</blockquote>\n"
    blocks = []
    for c in result["categories"]:
        if not c["picks"]:
            continue
        if style == "brief":
            parts = [f"{c['icon']} <b>{e(c['label'])}</b> <i>· {len(c['picks'])}건</i>"]
            parts += [_article_brief(i, a) for i, a in enumerate(c["picks"])]
            blocks.append("\n".join(parts) + "\n\n")
        elif style == "card":
            parts = [f"{LINE}\n{c['icon']} <b>{e(c['label'])}</b>  <code>TOP {len(c['picks'])}</code>\n{LINE}"]
            parts += [_article_card(i, a) for i, a in enumerate(c["picks"])]
            blocks.append("\n\n".join(parts) + "\n\n")
        else:
            parts = [f"\n{c['icon']} <b>{e(c['label'])}</b>"]
            if c.get("brief"):
                parts.append(f"<i>{e(c['brief'])}</i>")
            parts += [_article_compact(i, a) for i, a in enumerate(c["picks"])]
            blocks.append("\n".join(parts) + "\n")

    tail = f"{LINE}\n" if style == "card" else ""
    tail += f"<i>수집 {result.get('collected', 0)}건 → {total}건 선정</i>"
    if dash:
        tail += f"\n📊 <a href=\"{html.escape(dash)}\">대시보드에서 전체 보기</a>"
    tail += f"\n\n{e(cfg['channel_footer'])}" + "".join("\n" + x for x in disclaimer_lines(cfg))

    # 나뉜 메시지마다 맨 밑에 대시보드 링크 (마지막 메시지는 tail에 이미 있음)
    foot = f"\n📊 <a href=\"{html.escape(dash)}\">대시보드에서 전체 보기</a>" if dash else ""
    room = LIMIT - vlen(foot)
    msgs, cur = [], head + "\n"
    for b in blocks:
        if vlen(cur) + vlen(b) > room and cur.strip():
            msgs.append(cur.rstrip() + "\n" + foot); cur = b
        else:
            cur += b
    if vlen(cur) + vlen(tail) > LIMIT:
        msgs.append(cur.rstrip() + "\n" + foot); cur = ""
    msgs.append((cur + tail).strip())
    return msgs


def top_preview_url(result: dict) -> str:
    """첫 메시지에 띄울 링크 미리보기: 전체 최고점 기사 (구글 우회링크 말고 원문링크 우선)."""
    picks = [a for c in result["categories"] for a in c["picks"]]
    picks.sort(key=lambda a: (-a.get("score", 0), "news.google.com" in a["url"]))
    return picks[0]["url"] if picks else ""


def send(messages: list[str], chat_id: str | None = None, preview_url: str = "",
         last_markup: dict | None = None) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = (chat_id or os.environ.get("TELEGRAM_CHAT_ID", "")).strip()
    if not token or not chat:
        log.warning("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID 미설정 → 전송 생략")
        return False
    ok = True
    for idx, m in enumerate(messages):
        lp = {"is_disabled": True}
        if idx == 0 and preview_url:
            lp = {"url": preview_url, "prefer_large_media": True, "show_above_text": False}
        for attempt in range(3):
            try:
                r = requests.post(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    json={"chat_id": chat, "text": m, "parse_mode": "HTML", "link_preview_options": lp,
                          **({"reply_markup": last_markup} if last_markup and idx == len(messages) - 1 else {})},
                    timeout=15,
                )
                if r.ok:
                    break
                log.error("텔레그램 오류 %s: %s", r.status_code, r.text[:200])
                if r.status_code == 429:
                    time.sleep(int(r.json().get("parameters", {}).get("retry_after", 5)))
                    continue
                if r.status_code == 400:     # 형식 문제 → 링크 빼고 일반 텍스트로 재시도
                    m = html.unescape(re.sub(r"<[^>]+>", "", m))
                    r2 = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                                       json={"chat_id": chat, "text": m,
                                             "disable_web_page_preview": True}, timeout=15)
                    if r2.ok:
                        break
                ok = False
                break
            except requests.RequestException as ex:
                log.warning("텔레그램 연결 실패(%d/3): %s", attempt + 1, ex)
                time.sleep(3 * (attempt + 1))
        else:
            ok = False
        time.sleep(1)
    log.info("텔레그램 %d개 메시지 전송 %s", len(messages), "완료" if ok else "일부 실패")
    return ok


def view_buttons(dash: str, iv_url: str = "") -> dict | None:
    """마지막 메시지 아래 버튼: [📊 대시보드] [⚡ 텔레그램에서 보기] (대시보드가 먼저)."""
    row = []
    if dash:
        row.append({"text": "📊 대시보드", "url": dash})
    if iv_url:
        row.append({"text": "⚡ 텔레그램에서 보기", "url": iv_url})
    return {"inline_keyboard": [row]} if row else None


def link_buttons(result: dict, per_row: int = 4) -> dict:
    """이미지 번호와 같은 원문 링크 버튼: 분야별로 [🚢1][🚢2]... 줄 단위 배치."""
    rows = []
    for c in result["categories"]:
        btns = [{"text": f"{c['icon']}{i+1}", "url": a["url"]}
                for i, a in enumerate(c["picks"]) if a.get("url", "").startswith("http")]
        rows += [btns[j:j + per_row] for j in range(0, len(btns), per_row)]
    return {"inline_keyboard": rows}


def send_photo(png_path, caption: str = "", chat_id: str | None = None,
               reply_markup: dict | None = None) -> bool:
    """요약 이미지 전송 (캡션은 HTML, 1024자 이내)."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = (chat_id or os.environ.get("TELEGRAM_CHAT_ID", "")).strip()
    if not token or not chat or not png_path:
        return False
    for attempt in range(3):
        try:
            with open(png_path, "rb") as f:
                data = {"chat_id": chat, "caption": caption[:1024], "parse_mode": "HTML"}
                if reply_markup:
                    data["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)
                r = requests.post(f"https://api.telegram.org/bot{token}/sendPhoto", data=data,
                                  files={"photo": ("clipping.png", f, "image/png")}, timeout=60)
            if r.ok:
                log.info("텔레그램 이미지 전송 완료")
                return True
            log.error("이미지 전송 오류 %s: %s", r.status_code, r.text[:200])
            if r.status_code != 429:
                return False
            time.sleep(5)
        except (requests.RequestException, OSError) as ex:
            log.warning("이미지 전송 실패(%d/3): %s", attempt + 1, ex)
            time.sleep(3)
    return False


def send_document(path, filename: str, caption: str = "", chat_id: str | None = None) -> bool:
    """파일 첨부 전송 (대시보드 HTML 등)."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = (chat_id or os.environ.get("TELEGRAM_CHAT_ID", "")).strip()
    if not token or not chat or not path:
        return False
    for attempt in range(3):
        try:
            with open(path, "rb") as f:
                r = requests.post(f"https://api.telegram.org/bot{token}/sendDocument",
                                  data={"chat_id": chat, "caption": caption[:1024], "parse_mode": "HTML"},
                                  files={"document": (filename, f, "text/html")}, timeout=60)
            if r.ok:
                log.info("텔레그램 파일 전송 완료: %s", filename)
                return True
            log.error("파일 전송 오류 %s: %s", r.status_code, r.text[:200])
            if r.status_code != 429:
                return False
            time.sleep(5)
        except (requests.RequestException, OSError) as ex:
            log.warning("파일 전송 실패(%d/3): %s", attempt + 1, ex)
            time.sleep(3)
    return False
