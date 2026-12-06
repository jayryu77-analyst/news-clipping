/**
 * 뉴스 클리핑 텔레그램 명령 접수 (Cloudflare Worker)
 *
 * 텔레그램 → (웹훅) → 이 Worker → GitHub Actions 실행 → 3~4분 뒤 결과 전송
 * 본인 개인 대화방(ADMIN_CHAT_ID)에서 보낸 명령만 받음.
 *
 * Worker 설정(Settings → Variables and Secrets)에 넣을 값:
 *   TELEGRAM_BOT_TOKEN  (Secret)  텔레그램 봇 토큰
 *   ADMIN_CHAT_ID       (Secret)  본인 개인 대화방 ID
 *   GH_TOKEN            (Secret)  GitHub 토큰 (news-clipping 저장소 Actions 읽기/쓰기 권한)
 *   WEBHOOK_SECRET      (Secret)  아무 영문·숫자 조합 (웹훅 위조 방지)
 *   GH_REPO             (Text)    jayryu77-analyst/news-clipping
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
  async fetch(request, env) {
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
  const how = (e) => (e === "schedule" ? "자동" : "수동");
  return "📋 <b>최근 실행</b>\n" +
    runs.map((x) => `${icon(x)} · ${when(x.created_at)} · ${how(x.event)} · <a href="${x.html_url}">기록</a>`).join("\n");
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
