"""대시보드 HTML 생성 (파일 하나에 데이터·디자인 모두 포함, 더블클릭으로 열림)."""
import html
import json
from pathlib import Path

from .util import OUT_DIR

ACCENT = {"logistics": "#0f7b83", "energy": "#c2631a", "governance": "#4c4fc4"}


def render(result: dict, cfg: dict, archive: list[str]) -> str:
    data = json.dumps(result, ensure_ascii=False).replace("</", "<\\/")
    arch = json.dumps(archive, ensure_ascii=False)
    accents = json.dumps(ACCENT)
    title = f"Morning Clipping · {result['date']}"
    return (TEMPLATE
            .replace("__TITLE__", html.escape(title))
            .replace("__DATA__", data)
            .replace("__ARCHIVE__", arch)
            .replace("__ACCENT__", accents)
            .replace("__AUTHOR__", html.escape(cfg.get("author_header", "")))
            .replace("__CHANNEL__", html.escape(cfg.get("channel_footer", ""))))


def write_dashboard(result: dict, cfg: dict) -> Path:
    OUT_DIR.mkdir(exist_ok=True)
    dated = sorted((p.stem for p in OUT_DIR.glob("20??-??-??.html")), reverse=True)
    archive = sorted(set(dated) | {result["date"]}, reverse=True)[:60]
    page = render(result, cfg, archive)
    path = OUT_DIR / f"{result['date']}.html"
    path.write_text(page, encoding="utf-8")
    (OUT_DIR / "index.html").write_text(page, encoding="utf-8")   # 항상 최신본
    # 텔레그램 첨부용: 다른 날짜 링크 없이 오늘 것만 (단독 파일로 열려도 깨지지 않게)
    (OUT_DIR / f"share_{result['date']}.html").write_text(render(result, cfg, [result["date"]]), encoding="utf-8")
    return path


TEMPLATE = r"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=Fraunces:opsz,wght@9..144,600;9..144,800&display=swap">
<style>
:root{
  --paper:#f5f3ee; --card:#fffdf9; --ink:#17191f; --sub:#5b6170; --mute:#9097a5;
  --line:#e3dfd5; --soft:#efece4; --hot:#c8332b;
  --sans:"Pretendard Variable",Pretendard,"Noto Sans KR","Malgun Gothic",sans-serif;
  --mono:"IBM Plex Mono",ui-monospace,Consolas,monospace;
  --serif:"Fraunces",Georgia,serif;
}
[data-theme=dark]{
  --paper:#111318; --card:#181b22; --ink:#e8eaef; --sub:#a3a9b6; --mute:#6c7383;
  --line:#272b35; --soft:#1f232c; --hot:#ff6b5e;
}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--paper);color:var(--ink);font-family:var(--sans);font-size:14px;line-height:1.6;
  -webkit-font-smoothing:antialiased}
a{color:inherit}
.wrap{max-width:1360px;margin:0 auto;padding:28px 24px 60px}

/* masthead */
.mast{display:grid;grid-template-columns:1fr auto;align-items:end;gap:16px;
  border-bottom:3px double var(--ink);padding-bottom:14px}
.kicker{font-family:var(--mono);font-size:11px;letter-spacing:.18em;color:var(--sub);text-transform:uppercase}
.brand{font-family:var(--serif);font-weight:800;font-size:clamp(34px,5vw,56px);letter-spacing:-.02em;line-height:1}
.brand em{font-style:normal;color:var(--hot)}
.byline{margin-top:8px;font-size:13px;color:var(--sub)}
.byline b{color:var(--ink)}
.tools{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end}
.tools select,.tools button,.tools input{font:600 12px var(--sans);color:var(--ink);background:var(--card);
  border:1px solid var(--line);border-radius:8px;padding:8px 12px;cursor:pointer}
.tools input{cursor:text;width:170px;font-weight:500}
.tools button:hover,.tools select:hover{border-color:var(--ink)}

/* meta strip */
.strip{display:flex;gap:22px;flex-wrap:wrap;padding:12px 2px;border-bottom:1px solid var(--line);
  font-family:var(--mono);font-size:11.5px;color:var(--sub)}
.strip b{color:var(--ink);font-weight:600}
.mode{padding:1px 8px;border-radius:99px;border:1px solid var(--line)}
.mode.claude{border-color:#2f8f5b;color:#2f8f5b}
.mode.keyword{border-color:var(--hot);color:var(--hot)}

/* briefs */
.briefs{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:22px 0 26px}
.brief{background:var(--card);border:1px solid var(--line);border-top:4px solid var(--acc);
  border-radius:10px;padding:14px 16px;cursor:pointer;transition:transform .15s}
.brief:hover{transform:translateY(-2px)}
.brief .lab{font-size:12px;font-weight:700;color:var(--acc);letter-spacing:.02em}
.brief .txt{font-size:15px;font-weight:600;margin-top:4px;line-height:1.45}
.brief .top{font-size:12px;color:var(--sub);margin-top:8px;display:-webkit-box;-webkit-line-clamp:1;
  -webkit-box-orient:vertical;overflow:hidden}

/* columns */
.cols{display:grid;grid-template-columns:repeat(3,1fr);gap:22px;align-items:start}
.col h2{display:flex;align-items:center;gap:8px;font-size:17px;font-weight:800;padding-bottom:10px;
  border-bottom:2px solid var(--acc);margin-bottom:12px}
.col h2 .n{margin-left:auto;font:600 11px var(--mono);color:var(--mute)}
.col.hide{display:none}

.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px 12px;
  margin-bottom:12px;position:relative;transition:box-shadow .15s,border-color .15s}
.card:hover{border-color:var(--acc);box-shadow:0 6px 22px rgba(0,0,0,.07)}
.card.lead{border-left:4px solid var(--acc)}
.row1{display:flex;align-items:center;gap:8px;margin-bottom:6px}
.rank{font:800 20px var(--serif);color:var(--acc);width:24px}
.score{font:600 11px var(--mono);padding:2px 7px;border-radius:5px;background:var(--soft);color:var(--sub)}
.score.hi{background:var(--hot);color:#fff}
.stars{font-size:11px;letter-spacing:1px;color:#e0a526}
.stars i{font-style:normal;color:var(--line)}
.tag{margin-left:auto;font-size:11px;font-weight:700;color:var(--acc);background:color-mix(in srgb,var(--acc) 10%,transparent);
  padding:2px 8px;border-radius:99px}
.card h3{font-size:15.5px;font-weight:700;line-height:1.45;letter-spacing:-.01em}
.card h3 a{text-decoration:none;background:linear-gradient(var(--acc),var(--acc)) 0 100%/0 2px no-repeat;
  transition:background-size .2s}
.card h3 a:hover{background-size:100% 2px}
.orig{font-size:12px;color:var(--mute);margin-top:3px}
.sum{list-style:none;margin-top:9px;display:grid;gap:4px}
.sum li{display:grid;grid-template-columns:42px 1fr;gap:6px;font-size:13px;color:var(--sub);line-height:1.5}
.sum li span{font:600 10.5px var(--mono);color:var(--mute);padding-top:2px}
.sum li:last-child{color:var(--ink);font-weight:600}
.sum li:last-child span{color:var(--acc)}
.foot{display:flex;align-items:center;gap:10px;margin-top:10px;padding-top:9px;border-top:1px dashed var(--line);
  font:500 11.5px var(--mono);color:var(--mute)}
.foot .src{color:var(--sub);font-family:var(--sans);font-weight:600}
.foot a.go{margin-left:auto;text-decoration:none;font-family:var(--sans);font-weight:700;font-size:12px;
  color:var(--acc);border:1px solid var(--acc);border-radius:6px;padding:3px 10px}
.foot a.go:hover{background:var(--acc);color:#fff}
.basis{font:600 10.5px var(--sans);color:var(--mute);border:1px dashed var(--mute);border-radius:4px;padding:1px 6px}
.lead-txt{margin-top:8px;font-size:12.5px;color:var(--sub);line-height:1.55;display:-webkit-box;-webkit-line-clamp:3;
  -webkit-box-orient:vertical;overflow:hidden}
.empty{padding:30px;text-align:center;color:var(--mute);border:1px dashed var(--line);border-radius:10px}
.nores{display:none;padding:40px;text-align:center;color:var(--mute)}

footer{margin-top:40px;padding-top:14px;border-top:1px solid var(--line);display:flex;justify-content:space-between;
  flex-wrap:wrap;gap:8px;font:500 11.5px var(--mono);color:var(--mute)}

@media (max-width:1050px){.cols,.briefs{grid-template-columns:1fr 1fr}}
@media (max-width:700px){.cols,.briefs{grid-template-columns:1fr}.mast{grid-template-columns:1fr}.tools{justify-content:flex-start}}
@media print{.tools{display:none}body{background:#fff}.card{break-inside:avoid}}
</style>
</head>
<body>
<div class="wrap">
  <header class="mast">
    <div>
      <div class="kicker" id="kicker"></div>
      <div class="brand">Morning <em>Clipping</em></div>
      <div class="byline"><b>__AUTHOR__</b> · 물류·항공·해운 / 에너지 / 지배구조·지주회사</div>
    </div>
    <div class="tools">
      <input id="q" type="search" placeholder="🔍 키워드 검색">
      <select id="arch" title="지난 클리핑"></select>
      <button id="theme" title="다크/라이트">◐ 테마</button>
      <button onclick="window.print()" title="인쇄·PDF 저장">⎙ 인쇄</button>
    </div>
  </header>
  <div class="strip" id="strip"></div>
  <section class="briefs" id="briefs"></section>
  <section class="cols" id="cols"></section>
  <div class="nores" id="nores">검색 결과가 없음</div>
  <footer>
    <span>제목·[원문 보기]를 누르면 기사 원문이 새 탭으로 열림</span>
    <span>__CHANNEL__</span>
  </footer>
</div>

<script>
const D = __DATA__;
const ARCHIVE = __ARCHIVE__;
const ACC = __ACCENT__;
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));

/* theme (저장 실패해도 동작) */
const getPref = () => { try { return localStorage.getItem("nc-theme"); } catch { return null; } };
const setPref = v => { try { localStorage.setItem("nc-theme", v); } catch {} };
const applyTheme = t => document.documentElement.setAttribute("data-theme", t);
applyTheme(getPref() || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
$("#theme").onclick = () => { const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark"; applyTheme(t); setPref(t); };

/* header */
$("#kicker").textContent = `${D.date_label} · ${D.generated_at.slice(11,16)} KST 발행`;
const total = D.categories.reduce((s,c)=>s+c.picks.length,0);
const modeTxt = {claude:"Claude 선정·요약", keyword:"키워드 선정 (요약 없음)", none:"-"}[D.mode] || D.mode;
$("#strip").innerHTML =
  `<span>수집 <b>${D.collected}</b>건</span><span>선정 <b>${total}</b>건</span>` +
  `<span>대상 기간 <b>${D.lookback_hours}h</b></span><span class="mode ${D.mode}">${modeTxt}</span>` +
  (D.source_note ? `<span>${esc(D.source_note)}</span>` : "");

/* archive */
const sel = $("#arch");
ARCHIVE.forEach(d => { const o = document.createElement("option"); o.value = d; o.textContent = "📅 " + d; if (d === D.date) o.selected = true; sel.appendChild(o); });
sel.onchange = () => { location.href = sel.value + ".html"; };

/* briefs */
$("#briefs").innerHTML = D.categories.map(c => `
  <div class="brief" style="--acc:${ACC[c.id]}" onclick="document.getElementById('col-${c.id}').scrollIntoView({behavior:'smooth'})">
    <div class="lab">${c.icon} ${esc(c.label)}</div>
    <div class="txt">${esc(c.brief || (c.picks[0] ? (c.picks[0].title_ko || c.picks[0].title) : "오늘 선정 기사 없음"))}</div>
    ${c.brief && c.picks[0] ? `<div class="top">TOP · ${esc(c.picks[0].title_ko || c.picks[0].title)}</div>` : ""}
  </div>`).join("");

/* cards */
const LBL = ["사실","배경","시사점"];
const stars = s => { const k = Math.round(s/2); return "★".repeat(k) + `<i>${"★".repeat(5-k)}</i>`; };
const ago = iso => { if(!iso) return ""; const h = (Date.now()-new Date(iso))/36e5;
  return h < 1 ? `${Math.max(1,Math.round(h*60))}분 전` : h < 24 ? `${Math.round(h)}시간 전` : iso.slice(5,10).replace("-","/"); };

$("#cols").innerHTML = D.categories.map(c => `
  <div class="col" id="col-${c.id}" style="--acc:${ACC[c.id]}">
    <h2>${c.icon} ${esc(c.label)}<span class="n">TOP ${c.picks.length}</span></h2>
    ${c.picks.length ? c.picks.map((a,i) => {
      const t = a.title_ko || a.title;
      const sum = (a.summary||[]).map((s,j)=>`<li><span>${LBL[j]||""}</span>${esc(s)}</li>`).join("");
      return `<article class="card ${i===0?"lead":""}" data-text="${esc((t+" "+a.title+" "+(a.summary||[]).join(" ")+" "+a.source).toLowerCase())}">
        <div class="row1"><span class="rank">${i+1}</span>
          <span class="score ${a.score>=8?"hi":""}">${a.score}/10</span><span class="stars">${stars(a.score)}</span>
          ${a.tag?`<span class="tag">#${esc(a.tag)}</span>`:""}</div>
        <h3><a href="${esc(a.url)}" target="_blank" rel="noopener">${esc(t)}</a></h3>
        ${a.lang==="en" && t!==a.title ? `<div class="orig">${esc(a.title)}</div>` : ""}
        ${sum ? `<ul class="sum">${sum}</ul>` : (a.snippet ? `<p class="lead-txt">${esc(a.snippet)}</p>` : "")}
        <div class="foot"><span class="src">${esc(a.source)}</span><span>${ago(a.published)}</span>${a.basis==="title" && sum ? `<span class="basis" title="기사 요약문을 확보하지 못해 제목만 보고 요약함 — 원문 확인 권장">제목 기반</span>` : ""}
          <a class="go" href="${esc(a.url)}" target="_blank" rel="noopener">원문 보기 ↗</a></div>
      </article>`;
    }).join("") : `<div class="empty">오늘 선정된 기사 없음</div>`}
  </div>`).join("");

/* search */
$("#q").oninput = e => {
  const q = e.target.value.trim().toLowerCase(); let shown = 0;
  document.querySelectorAll(".card").forEach(el => { const ok = !q || el.dataset.text.includes(q); el.style.display = ok ? "" : "none"; if (ok) shown++; });
  $("#nores").style.display = shown ? "none" : "block";
};
</script>
</body>
</html>"""
