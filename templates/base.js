// 두 화면(오늘 기사, 이슈별 보기)이 함께 쓰는 동작: 검색, 날짜, 테마, 인쇄
let q = '';
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
const url = u => /^https?:/i.test(u || '') ? esc(u) : '#';
const T = a => a.title_ko || a.title;
const link = a => `<a href="${url(a.url)}" target="_blank" rel="noopener">${esc(T(a))}</a>`;
const go = a => `<a class="go" href="${url(a.url)}" target="_blank" rel="noopener">원문 보기</a>`;
const orig = a => a.lang === 'en' && T(a) !== a.title ? `<p class="m">${esc(a.title)}</p>` : '';
const when = a => a.published ? `${+a.published.slice(5, 7)}/${+a.published.slice(8, 10)} ${a.published.slice(11, 16)}` : '';
// 중요도: 8점 이상은 꽉 찬 색, 7점은 옅은 색
const sc = s => `<i class="${s >= 8 ? 'hi' : s >= 7 ? 'mid' : ''}" title="중요도, 10점 만점">${+s || 0}점</i> `;
const meta = (a, more = '') => `<p class="m">${sc(a.score)}${more}<b>${esc(a.source)}</b> ${when(a)}${a.basis === 'title' && a.summary?.length ? ', 제목만 보고 요약' : ''}</p>`;
// 요약이 세 줄일 때만 마지막 줄이 시사점. 두 줄이면 이름을 붙이지 않음. 요약이 없으면 기사 소개글.
const sum = a => { const s = a.summary || []; return `<div class="s">${s.length ? s.map((x, i) => i === 2 ? `<p class="k"><em>시사점</em>${esc(x)}</p>` : `<p>${esc(x)}</p>`).join('') : a.snippet ? `<p>${esc(a.snippet)}</p>` : ''}</div>`; };
const last = a => esc((a.summary || []).at(-1) || '');
const chev = '<svg class="ch" viewBox="0 0 12 12" aria-hidden="true"><path d="M2 4l4 4 4-4"/></svg>';
const pref = v => { try { return v ? localStorage.setItem('nc-theme', v) : localStorage.getItem('nc-theme'); } catch { return null; } };
function start({ at, dates, now, search = '기사 검색', draw }) {
  const root = document.documentElement, app = $('#app');
  $('#at').textContent = at;
  if (dates && dates.length < 2) $('#sw').remove();      // 파일 하나만 따로 보낼 때는 다른 화면 단추를 뺌
  $('.tools').innerHTML = `<input id="q" type="search" placeholder="${search}" aria-label="${search}">${dates ? `<select id="day" aria-label="지난 클리핑">${dates.map(d => `<option value="${d}" ${d === now ? 'selected' : ''}>${+d.slice(5, 7)}월 ${+d.slice(8)}일</option>`).join('')}</select>` : ''}<button id="theme"></button>${dates ? '<button id="print">인쇄</button>' : ''}`;
  const theme = t => { root.dataset.theme = t; $('#theme').textContent = t === 'dark' ? '밝게' : '어둡게'; };
  theme(pref() || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'));
  $('#theme').onclick = () => { const t = root.dataset.theme === 'dark' ? 'light' : 'dark'; theme(t); pref(t); };
  if (dates) { $('#day').onchange = e => { location.href = e.target.value + '.html'; }; $('#print').onclick = () => print(); }
  const redraw = () => { app.innerHTML = draw(); };
  $('#q').oninput = e => { q = e.target.value.trim().toLowerCase(); redraw(); };
  redraw();
  return redraw;
}
