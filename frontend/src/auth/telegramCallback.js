/** Read Telegram OIDC query params, including hash-fragment fallbacks. */
export function readTelegramCallbackParams(
  search = typeof window !== "undefined" ? window.location.search : "",
  hash = typeof window !== "undefined" ? window.location.hash : "",
) {
  const query = new URLSearchParams(search || "");
  const fragment = new URLSearchParams(String(hash || "").replace(/^#/, ""));
  const pick = (key) => query.get(key) || fragment.get(key);
  return {
    code: pick("code"),
    state: pick("state"),
    error: pick("error_description") || pick("error"),
    tgAuthResult: pick("tgAuthResult"),
  };
}

export function decodeTgAuthResult(raw) {
  if (!raw) return null;
  try {
    const padded =
      String(raw).replace(/-/g, "+").replace(/_/g, "/") +
      "=".repeat((4 - (String(raw).length % 4)) % 4);
    const json =
      typeof atob === "function"
        ? atob(padded)
        : Buffer.from(padded, "base64").toString("utf8");
    const data = JSON.parse(json);
    if (!data || typeof data !== "object") return null;
    return data;
  } catch {
    return null;
  }
}

export function telegramCompleteBody(payload = {}) {
  const body = {};
  if (payload.code && payload.state) {
    body.code = payload.code;
    body.state = payload.state;
    return body;
  }
  if (payload.widget) body.widget = payload.widget;
  if (payload.tg_auth_result) body.tg_auth_result = payload.tg_auth_result;
  return body;
}
