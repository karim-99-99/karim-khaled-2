import axios from "axios";
import { resolveApiBase } from "./apiBase";

const baseURL = resolveApiBase();

// Render free tier cold-starts can take 30–60s; keep timeout high but warm the API early.
const client = axios.create({ baseURL, timeout: 60000 });

const AUTH_FREE_PATHS = [
  "/auth/login/",
  "/auth/register/",
  "/auth/refresh/",
  "/auth/telegram/",
];

function requestPath(config) {
  return String(config?.url || "");
}

function isAuthFreeRequest(config) {
  const url = requestPath(config);
  return AUTH_FREE_PATHS.some((part) => url.includes(part));
}

client.interceptors.request.use((config) => {
  // A stale Bearer token makes even the login call carry a dead session.
  // Login/register/refresh must go out without Authorization.
  if (isAuthFreeRequest(config)) {
    if (config.headers) {
      delete config.headers.Authorization;
    }
    return config;
  }
  const token = localStorage.getItem("access");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

let refreshPromise = null;

export function refreshAccess() {
  if (!refreshPromise) {
    const refresh = localStorage.getItem("refresh");
    if (!refresh) {
      return Promise.reject(new Error("NO_REFRESH"));
    }
    refreshPromise = axios
      .post(`${baseURL}/auth/refresh/`, { refresh }, { timeout: 60000 })
      .then(({ data }) => {
        // A newer login may have replaced this session while refresh was in flight.
        if (localStorage.getItem("refresh") !== refresh) {
          return localStorage.getItem("access");
        }
        localStorage.setItem("access", data.access);
        if (data.refresh) localStorage.setItem("refresh", data.refresh);
        return data.access;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

/** Ensure a usable access token exists (refresh when missing/about to be needed). */
export async function ensureAccessToken() {
  const access = localStorage.getItem("access");
  const refresh = localStorage.getItem("refresh");
  if (!refresh) return null;
  if (!access) {
    return refreshAccess();
  }
  return access;
}

function clearAuth() {
  localStorage.removeItem("access");
  localStorage.removeItem("refresh");
  localStorage.removeItem("user");
}

function isAuthFailure(err) {
  const status = err?.response?.status;
  return status === 401 || status === 403;
}

client.interceptors.response.use(
  (res) => res,
  async (error) => {
    const original = error.config;
    if (
      error.response?.status === 401 &&
      original &&
      !original._retry &&
      !isAuthFreeRequest(original) &&
      localStorage.getItem("refresh")
    ) {
      original._retry = true;
      const refreshAtFailure = localStorage.getItem("refresh");
      try {
        const access = await refreshAccess();
        original.headers = original.headers || {};
        original.headers.Authorization = `Bearer ${access}`;
        return client(original);
      } catch (refreshErr) {
        // Only wipe the session that actually failed. A login that finished
        // while this refresh was in flight must keep its new tokens.
        if (
          isAuthFailure(refreshErr) &&
          localStorage.getItem("refresh") === refreshAtFailure
        ) {
          clearAuth();
          if (!window.location.pathname.startsWith("/login")) {
            window.location.href = "/login";
          }
        }
      }
    }
    return Promise.reject(error);
  },
);

/** Fire-and-forget ping so Render/Neon wake before the user needs data. */
export function warmApi() {
  const url = `${String(baseURL).replace(/\/$/, "")}/health/`;
  axios.get(url, { timeout: 55000 }).catch(() => {});
}

/** Keep the free-tier API awake while the tab is open. */
export function startApiKeepAlive(intervalMs = 4 * 60 * 1000) {
  warmApi();
  const id = window.setInterval(() => warmApi(), intervalMs);
  return () => window.clearInterval(id);
}

export default client;
