import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import client from "../api/client";
import { postAuthPath } from "../auth/postAuth";
import { useAuth } from "../auth/AuthContext";
import {
  decodeTgAuthResult,
  readTelegramCallbackParams,
  telegramCompleteBody,
} from "../auth/telegramCallback";

/** Shared across StrictMode remounts so we don't abandon an in-flight login. */
const completedByState = new Map();
const inflightByState = new Map();

function payloadKey(payload) {
  return payload?.state || payload?.tg_auth_result || "widget";
}

function waitForOpenerMessage(type, timeoutMs, match, signal) {
  return new Promise((resolve) => {
    const cleanup = () => {
      window.clearTimeout(timer);
      window.removeEventListener("message", onMsg);
      signal?.removeEventListener("abort", onAbort);
    };
    const timer = window.setTimeout(() => {
      cleanup();
      resolve(null);
    }, timeoutMs);
    function onMsg(event) {
      if (event.origin !== window.location.origin) return;
      const data = event.data || {};
      if (data.type !== type) return;
      if (match && !match(data)) return;
      cleanup();
      resolve(data);
    }
    function onAbort() {
      cleanup();
      resolve(null);
    }
    window.addEventListener("message", onMsg);
    signal?.addEventListener("abort", onAbort);
    if (signal?.aborted) onAbort();
  });
}

function tryCloseWindow() {
  try {
    window.close();
  } catch {
    /* ignore */
  }
}

function stripHashFromUrl() {
  if (!window.location.hash) return;
  const url = `${window.location.pathname}${window.location.search}`;
  window.history.replaceState({}, "", url);
}

/**
 * Telegram OIDC return page.
 * Prefer posting code/state to the opener popup parent (hadafak).
 * If opener is missing (Telegram Desktop / same-tab redirect), finish login here.
 * Never complete in both windows — that used to bump auth_epoch twice and kick the user out.
 */
export default function TelegramCallback() {
  const { acceptTokens } = useAuth();
  const navigate = useNavigate();
  const [message, setMessage] = useState("جاري إكمال تسجيل تيليجرام…");
  const [failed, setFailed] = useState(false);
  const [retryKey, setRetryKey] = useState(0);

  useEffect(() => {
    let alive = true;
    const abort = new AbortController();

    async function applyTokens(tokens) {
      await acceptTokens({
        access: tokens.access || tokens.access_token,
        refresh: tokens.refresh,
        user: tokens.user,
      });
      if (!alive) return;
      setMessage("تم تسجيل الدخول بنجاح");
      navigate(postAuthPath(tokens.user), { replace: true });
    }

    async function exchange(payload) {
      const key = payloadKey(payload);
      if (completedByState.has(key)) {
        return completedByState.get(key);
      }
      if (inflightByState.has(key)) {
        return inflightByState.get(key);
      }
      const body = telegramCompleteBody(payload);
      const promise = client
        .post("/auth/telegram/complete/", body)
        .then((res) => {
          completedByState.set(key, res.data);
          return res.data;
        })
        .finally(() => {
          inflightByState.delete(key);
        });
      inflightByState.set(key, promise);
      return promise;
    }

    async function finishLocally(payload) {
      setFailed(false);
      setMessage("جاري إكمال تسجيل تيليجرام… قد يستغرق السيرفر حتى دقيقة");
      try {
        const tokens = await exchange(payload);
        await applyTokens(tokens);
      } catch (err) {
        if (localStorage.getItem("access")) {
          let cached = null;
          try {
            cached = JSON.parse(localStorage.getItem("user") || "null");
          } catch {
            cached = null;
          }
          if (alive) navigate(postAuthPath(cached), { replace: true });
          return;
        }
        if (!alive) return;
        setFailed(true);
        setMessage(
          err.code === "ECONNABORTED"
            ? "انتهت مهلة السيرفر — أعد المحاولة"
            : err.response?.data?.detail ||
                err.response?.data?.error ||
                err.message ||
                "فشل إكمال تسجيل تيليجرام",
        );
      }
    }

    const params = readTelegramCallbackParams();
    const widget = decodeTgAuthResult(params.tgAuthResult);
    stripHashFromUrl();

    const payload = {};
    if (params.code && params.state) {
      payload.code = params.code;
      payload.state = params.state;
    }
    if (widget) {
      payload.widget = widget;
      payload.tg_auth_result = params.tgAuthResult;
    }
    const hasLogin = Boolean((payload.code && payload.state) || payload.widget);

    async function run() {
      if (window.opener && !window.opener.closed && hasLogin) {
        window.opener.postMessage(
          { type: "TELEGRAM_LOGIN_SUCCESS", payload },
          window.location.origin,
        );
        setMessage("تم التأكيد — جاري تسجيل الدخول…");
        const ack = await waitForOpenerMessage(
          "TELEGRAM_LOGIN_ACK",
          2500,
          (data) => !payload.state || !data.state || data.state === payload.state,
          abort.signal,
        );
        if (!alive) return;
        if (!ack) {
          await finishLocally(payload);
          tryCloseWindow();
          return;
        }
        const done = await waitForOpenerMessage(
          "TELEGRAM_LOGIN_DONE",
          65000,
          (data) => !payload.state || !data.state || data.state === payload.state,
          abort.signal,
        );
        if (!alive) return;
        if (done?.ok || localStorage.getItem("access")) {
          tryCloseWindow();
          if (localStorage.getItem("access")) {
            navigate("/", { replace: true });
          }
          return;
        }
        await finishLocally(payload);
        tryCloseWindow();
        return;
      }

      if (window.opener && !window.opener.closed && !hasLogin) {
        window.opener.postMessage(
          {
            type: "TELEGRAM_LOGIN_ERROR",
            error: params.error || "تم إلغاء تسجيل تيليجرام",
          },
          window.location.origin,
        );
        setFailed(true);
        setMessage(params.error || "تعذّر إكمال تسجيل تيليجرام");
        window.setTimeout(() => tryCloseWindow(), 400);
        return;
      }

      if (hasLogin) {
        await finishLocally(payload);
        return;
      }
      setFailed(true);
      setMessage(params.error || "لا توجد بيانات تيليجرام");
    }

    run();
    return () => {
      alive = false;
      abort.abort();
    };
  }, [acceptTokens, navigate, retryKey]);

  function retry() {
    const params = readTelegramCallbackParams();
    const key = params.state || params.tgAuthResult || "widget";
    completedByState.delete(key);
    inflightByState.delete(key);
    setRetryKey((k) => k + 1);
  }

  return (
    <div className="card form-card" style={{ textAlign: "center" }}>
      <div className="spinner" style={{ marginBottom: 12 }}>
        {message}
      </div>
      {failed && (
        <div style={{ display: "flex", gap: 8, justifyContent: "center", flexWrap: "wrap" }}>
          <button type="button" className="btn btn-primary btn-sm" onClick={retry}>
            إعادة المحاولة
          </button>
          <Link to="/login" className="btn btn-secondary btn-sm">
            العودة لتسجيل الدخول
          </Link>
        </div>
      )}
    </div>
  );
}
