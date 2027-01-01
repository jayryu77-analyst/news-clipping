"""뉴스 클리핑 v2 — 실행 파일.

사용법
  python clipping.py              수집 → 선정 → 대시보드 → 텔레그램 전송
  python clipping.py --no-send    텔레그램 전송 없이 대시보드만 (미리보기)
  python clipping.py --open       끝나고 대시보드 자동으로 열기
  python clipping.py --resend     오늘 만든 결과를 텔레그램으로 다시 전송
  python clipping.py --auto       예약 실행용: 오늘 이미 그룹으로 보냈으면 건너뜀
"""
import argparse
import json
import os
import sys
import webbrowser
from datetime import datetime, timedelta

from src.util import (DATA_DIR, KST, OUT_DIR, kdate, load_config, load_env,
                      norm_title, now_kst, setup_logging)
from src.collector import collect_category, naver_summary
from src.ranker import rank_category, usage_summary
from src.render import write_dashboard
from src import telegram_send, snapshot, telegraph
from src.dedupe import merge_duplicates, similar_to_any

HISTORY = DATA_DIR / "sent_history.json"


def load_history() -> dict:
    try:
        return json.loads(HISTORY.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_history(hist: dict, picks: list, keep_days: int) -> None:
    today = now_kst().strftime("%Y-%m-%d")
    for a in picks:
        hist[norm_title(a["title"])] = today
    cutoff = (now_kst() - timedelta(days=max(keep_days, 7))).strftime("%Y-%m-%d")
    hist = {k: v for k, v in hist.items() if v >= cutoff}
    HISTORY.write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")


def allocate(cats: list, total: int, mn: int, mx: int) -> None:
    """중요도 기반 배분: 분야별 최소 mn건 보장 → 남은 자리는 전체 점수순으로, 분야당 최대 mx건."""
    for c in cats:
        c["picks"].sort(key=lambda a: (-a["score"],
                                       -(datetime.fromisoformat(a["published"]).timestamp() if a["published"] else 0)))
    chosen = {c["id"]: c["picks"][:mn] for c in cats}
    pool = [(c["id"], a) for c in cats for a in c["picks"][mn:]]
    pool.sort(key=lambda x: -x[1]["score"])
    used = sum(len(v) for v in chosen.values())
    for cid, a in pool:
        if used >= total:
            break
        if len(chosen[cid]) < mx:
            chosen[cid].append(a); used += 1
    for c in cats:
        cut = [a for a in c["picks"] if all(a is not b for b in chosen[c["id"]])]
        c["_cut"] = cut                                   # 한도 초과로 빠진 기사 (기록용)
        c["picks"] = sorted(chosen[c["id"]], key=lambda a: -a["score"])


def _pm_stats() -> dict:
    from src.pagemeta import STATS
    return dict(STATS)


def backfill(cats: list, extras: dict, mn: int, log) -> None:
    """분야가 mn건보다 적으면 예비 기사로 채움. 다른 분야 기사와 같은 이슈면 건너뜀.
    순서: Claude 예비(4점 미만, 요약 있음) → Claude가 안 고른 상위 후보(제목만)"""
    for c in cats:
        need = mn - len(c["picks"])
        if need <= 0:
            continue
        all_picks = [a for x in cats for a in x["picks"]]
        ex = extras.get(c["id"], {})
        pool = list(ex.get("reserves", []))
        for a in ex.get("unpicked", []):
            pool.append(dict(a, score=a.get("score", 3), title_ko=a["title"], summary=[], tg_line="", tag="",
                             basis="snippet" if a.get("snippet") else "title"))
        for a in pool:
            if need <= 0:
                break
            if similar_to_any(a, all_picks):
                continue
            a = dict(a, backfill=True)
            c["picks"].append(a); all_picks.append(a); need -= 1
            log.info("  [%s] 최소 %d건 보충: %s", c["id"], mn, (a.get("title_ko") or a["title"])[:30])
        if need > 0:
            log.warning("  [%s] 보충할 기사가 모자람 (%d건)", c["id"], len(c["picks"]))


def run(args, log) -> dict:
    cfg = load_config()
    now = now_kst()
    hours = cfg["monday_lookback_hours"] if now.weekday() == 0 else cfg["lookback_hours"]

    # 최근 며칠 내 이미 보낸 기사는 제외
    hist = load_history()
    cutoff = (now - timedelta(days=cfg.get("skip_repeat_days", 3))).strftime("%Y-%m-%d")
    recent = {k for k, v in hist.items() if v >= cutoff and v < now.strftime("%Y-%m-%d")}

    cats, collected, modes, all_picks = [], 0, set(), []
    extras, dropped = {}, []                         # 예비 기사 / 빠진 기사 기록
    for cat in cfg["categories"]:
        cands = collect_category(cat, hours)
        collected += len(cands)
        for a in cands:
            if norm_title(a["title"]) in recent:
                dropped.append({"category": cat["id"], "title": a["title"], "url": a.get("url", ""),
                                "source": a.get("source", ""), "score": None, "reason": "최근 며칠 내 이미 보냄"})
        cands = [a for a in cands if norm_title(a["title"]) not in recent]
        brief, picks, mode, extra = rank_category(cat, cands, cfg, hours)
        extras[cat["id"]] = extra
        modes.add(mode)
        all_picks += picks
        cats.append({"id": cat["id"], "icon": cat["icon"], "label": cat["label"],
                     "brief": brief, "picks": picks})

    merge_duplicates(cats, cfg, dropped)             # 같은 사건은 분야를 넘어 1건만
    mn = cfg.get("min_per_category", 3)
    allocate(cats, cfg.get("total_picks", 20), mn, cfg.get("max_per_category", 8))
    backfill(cats, extras, mn, log)                  # 분야별 최소 건수 보장
    for c in cats:
        for a in c.pop("_cut", []):
            dropped.append({"category": c["id"], "title": a.get("title_ko") or a["title"], "url": a.get("url", ""),
                            "source": a.get("source", ""), "score": a.get("score"), "reason": "배분 한도 초과"})
        used = {a.get("url") for a in c["picks"]}
        ex = extras.get(c["id"], {})
        for a in ex.get("reserves", []):
            if a.get("url") not in used:
                dropped.append({"category": c["id"], "title": a.get("title_ko") or a["title"], "url": a.get("url", ""),
                                "source": a.get("source", ""), "score": a.get("score"), "reason": "점수 미달(4점 미만)",
                                "tg_line": a.get("tg_line", "")})
        for a in ex.get("unpicked", [])[:15]:
            if a.get("url") not in used:
                dropped.append({"category": c["id"], "title": a["title"], "url": a.get("url", ""),
                                "source": a.get("source", ""), "score": None, "reason": "Claude 미선정(관련도 상위 후보)"})
    all_picks = [a for c in cats for a in c["picks"]]
    log.info("배분 결과: " + ", ".join(f"{c['label']} {len(c['picks'])}건" for c in cats))
    mode = "claude" if modes == {"claude"} else ("keyword" if "keyword" in modes else "none")
    result = {
        "date": now.strftime("%Y-%m-%d"), "date_label": kdate(now),
        "generated_at": now.isoformat(), "lookback_hours": hours,
        "collected": collected, "mode": mode, "categories": cats,
        "source_note": naver_summary(),
    }
    DATA_DIR.mkdir(exist_ok=True)
    try:                                             # 미리보기로 다시 만들어도 '오늘 그룹 전송함' 기록 유지 → 예약 실행 중복 전송 방지
        prev = json.loads((DATA_DIR / f"{result['date']}.json").read_text(encoding="utf-8"))
        if prev.get("sent_to"):
            result["sent_to"] = prev["sent_to"]
    except Exception:
        pass
    (DATA_DIR / f"{result['date']}.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA_DIR / f"{result['date']}_dropped.json").write_text(
        json.dumps({"date": result["date"], "count": len(dropped), "naver_ai_safe": _pm_stats(),
                    "dropped": dropped}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    log.info("빠진 기사 %d건 기록 → data/%s_dropped.json", len(dropped), result["date"])
    save_history(hist, all_picks, cfg.get("skip_repeat_days", 3))
    log.info(naver_summary())
    model = os.environ.get("CLAUDE_MODEL", "").strip() or cfg.get("claude_model", "")
    log.info(usage_summary(model))
    return result


def wait_for_network(log, max_wait_sec: int = 300) -> None:
    """PC가 절전에서 막 깨어난 경우 인터넷 연결될 때까지 최대 5분 대기."""
    import time
    import requests
    waited = 0
    while waited < max_wait_sec:
        try:
            requests.get("https://news.google.com", timeout=8)
            return
        except requests.RequestException:
            log.info("인터넷 연결 대기 중... (%d초)", waited)
            time.sleep(20); waited += 20
    log.warning("인터넷 연결 확인 실패 — 그대로 진행")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-send", action="store_true")
    ap.add_argument("--open", action="store_true")
    ap.add_argument("--resend", action="store_true")
    ap.add_argument("--auto", action="store_true", help="예약 실행용: 오늘 이미 그룹으로 보냈으면 건너뜀")
    ap.add_argument("--to-admin", action="store_true", help="그룹 대신 ADMIN_CHAT_ID(개인 대화방)로만 전송")
    args = ap.parse_args()

    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    load_env()
    log = setup_logging()
    if args.to_admin:
        admin_id = os.environ.get("ADMIN_CHAT_ID", "").strip()
        if admin_id:
            os.environ["TELEGRAM_CHAT_ID"] = admin_id
            log.info("--to-admin: 개인 대화방으로만 전송")
    cfg = load_config()
    log.info("===== 뉴스 클리핑 시작 =====")

    try:
        if args.resend:
            path = DATA_DIR / f"{now_kst():%Y-%m-%d}.json"
            result = json.loads(path.read_text(encoding="utf-8"))
        else:
            today_file = DATA_DIR / f"{now_kst():%Y-%m-%d}.json"
            is_auto = args.auto or os.environ.get("GITHUB_EVENT_NAME") == "schedule"
            if is_auto and today_file.exists():
                try:
                    if json.loads(today_file.read_text(encoding="utf-8")).get("sent_to") == "group":
                        log.info("오늘 클리핑은 이미 그룹으로 전송됨 → 예약 실행 건너뜀 (중복 방지)")
                        return
                except Exception:
                    pass
            wait_for_network(log)
            result = run(args, log)
        page = write_dashboard(result, cfg)
        log.info("대시보드: %s", page)

        total = sum(len(c["picks"]) for c in result["categories"])
        if total == 0:
            raise RuntimeError("선정된 기사가 0건 — 인터넷 연결 또는 검색어를 확인하세요")

        if not args.no_send and not args.to_admin and result["mode"] != "claude" and not cfg.get("send_on_fallback", False):
            log.warning("Claude 선정 실패(키워드 모드) → 그룹 전송 보류. 대시보드만 생성함")
            admin = os.environ.get("ADMIN_CHAT_ID", "").strip()
            if admin:
                telegram_send.send(["⚠️ 오늘 클리핑은 Claude 선정 실패로 그룹 전송을 보류함. 로그 확인 필요"], chat_id=admin)
        elif not args.no_send:
            png = snapshot.make_card(result, cfg) if cfg.get("tg_image", True) else None
            photo_ok = False
            if png:
                buttons = telegram_send.link_buttons(result) if cfg.get("tg_image_buttons", True) else None
                cap = (f"<b>{telegram_send.e(cfg['author_header'])}</b>\n"
                       f"📰 {telegram_send.e(result['date_label'])} 아침 뉴스 클리핑")
                if buttons:
                    cap += "\n👇 번호 버튼을 누르면 기사 원문이 열림"
                cap += f"\n\n{telegram_send.e(cfg['channel_footer'])}" + "".join("\n" + x for x in telegram_send.disclaimer_lines(cfg))
                photo_ok = telegram_send.send_photo(png, caption=cap, reply_markup=buttons)
            # 이미지가 실패했거나 tg_text=true 이면 텍스트 메시지도 전송
            if not photo_ok or cfg.get("tg_text", True):
                use_preview = cfg.get("tg_preview_top", True) and not png
                dash = telegram_send.dashboard_link(result, cfg)
                iv = telegraph.publish(result, cfg) if cfg.get("tg_instant_view", True) else ""
                # 미리보기 카드: Telegraph 페이지(텔레그램 '인스턴트 뷰' 버튼) 우선, 없으면 최고점 기사
                preview = iv or (telegram_send.top_preview_url(result) if use_preview else "")
                sent_ok = telegram_send.send(telegram_send.build_messages(result, cfg, iv_url=iv),
                                             preview_url=preview,
                                             last_markup=telegram_send.view_buttons(dash, iv))
                if sent_ok and not args.to_admin:      # 그룹 전송 기록 → 늦게 도는 예약 실행이 중복 전송 안 하게
                    result["sent_to"] = "group"
                    (DATA_DIR / f"{result['date']}.json").write_text(
                        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
            if cfg.get("tg_html", True):
                share = OUT_DIR / f"share_{result['date']}.html"
                telegram_send.send_document(
                    share, f"MorningClipping_{result['date']}.html",
                    caption="📎 <b>대시보드 파일</b>\n열면 웹 디자인 그대로 보이고, 제목·[원문 보기]를 누르면 기사로 이동함")
        if args.no_send:
            log.info("--no-send: 텔레그램 전송 생략")
            if cfg.get("tg_image", True):
                snapshot.make_card(result, cfg)      # 미리보기 때도 이미지 파일은 만들어 둠

        if args.open:
            webbrowser.open((OUT_DIR / "index.html").resolve().as_uri())
        log.info("===== 완료 (%d건 선정, 모드: %s) =====", total, result["mode"])
    except Exception as ex:
        log.exception("실패: %s", ex)
        admin = os.environ.get("ADMIN_CHAT_ID", "").strip()
        if admin:   # 오류 알림은 본인 채팅으로만
            telegram_send.send([f"⚠️ 뉴스 클리핑 실패: {telegram_send.e(str(ex)[:300])}"], chat_id=admin)
        sys.exit(1)


if __name__ == "__main__":
    main()
