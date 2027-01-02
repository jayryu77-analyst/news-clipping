/**
 * 뉴스 클리핑 텔레그램 명령 접수 (Cloudflare Worker)
 *
 * 텔레그램 → (웹훅) → 이 Worker → GitHub Actions 실행 → 3~4분 뒤 결과 전송
 * 본인 개인 대화방(ADMIN_CHAT_ID)에서 보낸 명령만 받음.
 *
 * 매일 아침 자동 실행도 맡음: Cron Trigger(30 21 * * * = 06:30 KST) → GitHub Actions auto 모드
 * 오늘 이미 그룹으로 보냈으면 GitHub 쪽에서 건너뜀.
 *
 * 배포 설정은 저장소 맨 위 wrangler.jsonc (이름, 실행 시각, GH_REPO).
 * Worker 설정(Settings → Variables and Secrets)에 Secret으로 넣을 값:
 *   GH_TOKEN            [필수]       GitHub 토큰 (news-clipping 저장소 Actions 읽기/쓰기 권한)
 *   TELEGRAM_BOT_TOKEN  [명령·알림]  텔레그램 봇 토큰
 *   ADMIN_CHAT_ID       [명령·알림]  본인 개인 대화방 ID
 *   WEBHOOK_SECRET      [명령]       아무 영문·숫자 조합 (웹훅 위조 방지). 없으면 명령을 모두 거절함
 */

const COMMANDS = {
  "/clip":    { mode: "send",    msg: "⏳ 수집 시작함. 3~4분 뒤 그룹으로 전송됨" },
  "/preview": { mode: "preview", msg: "⏳ 미리보기 수집 시작함. 3~4분 뒤 이 대화방으로만 전송됨" },
  "/resend":  { mode: "resend",  msg: "⏳ 오늘 결과를 그룹으로 다시 보냄 (1분 내외)" },
};

const HELP =
  "📰 <b>뉴스 클리핑 명령</b>\n\n" +
  "/clip — 지금 수집해서 그룹으로 전송\n" +
  "/preview — 지금 수집해서 나에게만 전송\n" +
  "/resend — 오늘 결과 재전송 (재수집 없음)\n" +
  "/status — 마지막 실행 상태 확인\n" +
  "/help — 이 안내";

export default {
  // 매일 06:30 KST 자동 실행 (시각은 wrangler.jsonc의 crons에서 정함)
  async scheduled(event, env) {
    try {
      await dispatch(env, "auto");
    } catch (e) {
      if (env.TELEGRAM_BOT_TOKEN && env.ADMIN_CHAT_ID) {
        await reply(env, env.ADMIN_CHAT_ID, "⚠️ 아침 자동 실행 요청 실패: " + escapeHtml(String(e.message || e)).slice(0, 300) +
                                            "\n/clip 을 보내면 바로 실행됨");
      }
      throw e;      // Cloudflare 실행 기록에도 실패로 남김
    }
  },

  async fetch(request, env) {
    if (request.method === "GET" && new URL(request.url).pathname === "/check") {
      return new Response(await checkToken(env), { headers: { "Content-Type": "text/plain; charset=utf-8" } });
    }
    if (request.method !== "POST") return new Response("ok");
    if (request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET) {
      return new Response("forbidden", { status: 403 });
    }

    const update = await request.json().catch(() => ({}));
    const msg = update.message || update.edited_message;
    if (!msg || !msg.text) return new Response("ok");

    const chatId = String(msg.chat.id);
    if (chatId !== String(env.ADMIN_CHAT_ID)) return new Response("ok");   // 본인 외 무시

    const cmd = msg.text.trim().split(/[\s@]/)[0].toLowerCase();
    try {
      if (COMMANDS[cmd]) {
        await dispatch(env, COMMANDS[cmd].mode);
        await reply(env, chatId, COMMANDS[cmd].msg);
      } else if (cmd === "/status") {
        await reply(env, chatId, await status(env));
      } else {
        await reply(env, chatId, HELP);
      }
    } catch (e) {
      await reply(env, chatId, "⚠️ 실행 요청 실패: " + escapeHtml(String(e.message || e)).slice(0, 300));
    }
    return new Response("ok");
  },
};

async function dispatch(env, mode) {
  const r = await fetch(
    `https://api.github.com/repos/${env.GH_REPO}/actions/workflows/clipping.yml/dispatches`,
    {
      method: "POST",
      headers: gh(env),
      body: JSON.stringify({ ref: "main", inputs: { mode } }),
    }
  );
  if (r.status !== 204) throw new Error(`GitHub ${r.status}: ${(await r.text()).slice(0, 200)}`);
}

// 주소 뒤에 /check 를 붙여 열면 GH_TOKEN이 맞는지만 확인함. 클리핑은 실행되지 않음.
// 없는 가지 이름으로 실행을 요청함 → 토큰과 권한이 맞으면 GitHub가 422(그런 가지 없음)로 거절
async function checkToken(env) {
  if (!env.GH_TOKEN) return "❌ GH_TOKEN이 없음. Runtime variables and secrets에 Secret으로 넣었는지 확인";
  let code;
  try {
    const r = await fetch(
      `https://api.github.com/repos/${env.GH_REPO}/actions/workflows/clipping.yml/dispatches`,
      { method: "POST", headers: gh(env), body: JSON.stringify({ ref: "token-check-no-such-branch" }) }
    );
    code = r.status;
  } catch (e) {
    return "⚠️ GitHub에 연결하지 못함. 잠시 뒤 다시 열어볼 것";
  }
  if (code === 422) return "✅ 정상. 토큰으로 클리핑을 실행할 수 있음 (이번 확인으로 실행되거나 전송된 것은 없음)";
  if (code === 401) return "❌ 토큰 값이 틀렸거나 만료됨 (GitHub 401)";
  if (code === 403 || code === 404) return `❌ 토큰 권한 부족. news-clipping 저장소의 Actions: Read and write 확인 (GitHub ${code})`;
  return `⚠️ 예상하지 못한 응답 (GitHub ${code})`;
}

async function status(env) {
  const r = await fetch(
    `https://api.github.com/repos/${env.GH_REPO}/actions/workflows/clipping.yml/runs?per_page=3`,
    { headers: gh(env) }
  );
  if (!r.ok) throw new Error(`GitHub ${r.status}`);
  const runs = (await r.json()).workflow_runs || [];
  if (!runs.length) return "아직 실행 기록 없음";
  const icon = (x) =>
    x.status !== "completed" ? "⏳ 진행 중" : x.conclusion === "success" ? "✅ 성공" : "❌ " + x.conclusion;
  const when = (t) =>
    new Date(t).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric",
                                          hour: "2-digit", minute: "2-digit" });
  const how = (x) => (x.event === "schedule" || /\(auto\)$/.test(x.display_title || "") ? "자동" : "수동");
  return "📋 <b>최근 실행</b>\n" +
    runs.map((x) => `${icon(x)} · ${when(x.created_at)} · ${how(x)} · <a href="${x.html_url}">기록</a>`).join("\n");
}

function gh(env) {
  return {
    Authorization: `Bearer ${env.GH_TOKEN}`,
    Accept: "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "news-clipping-worker",
    "Content-Type": "application/json",
  };
}

async function reply(env, chatId, text) {
  await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: chatId, text, parse_mode: "HTML",
                           link_preview_options: { is_disabled: true } }),
  });
}

function escapeHtml(s) {
  return s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
}
