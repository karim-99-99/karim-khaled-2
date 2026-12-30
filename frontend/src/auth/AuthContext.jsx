import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import client, { ensureAccessToken } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;

    async function bootstrap() {
      const refresh = localStorage.getItem("refresh");
      if (!refresh) {
        if (!cancelled) setLoading(false);
        return;
      }

      const cached = localStorage.getItem("user");
      if (cached) {
        try {
          setUser(JSON.parse(cached));
          // Paint saved account immediately; refresh profile in the background.
          if (!cancelled) setLoading(false);
        } catch {
          localStorage.removeItem("user");
        }
      }

      try {
        // Renew access before /auth/me so overnight expiry does not look like logout.
        await ensureAccessToken();
        const res = await client.get("/auth/me/");
        if (cancelled) return;
        setUser(res.data);
        localStorage.setItem("user", JSON.stringify(res.data));
      } catch (err) {
        if (cancelled) return;
        const status = err?.response?.status;
        // Confirmed logged-out only when tokens were cleared (auth reject).
        // Keep cached user on network / cold-start failures.
        if (
          (status === 401 || status === 403) &&
          !localStorage.getItem("refresh")
        ) {
          localStorage.removeItem("access");
          localStorage.removeItem("user");
          setUser(null);
        } else if (status === 401 || status === 403) {
          // Refresh left a session the API still rejects. Drop the cached
          // account so the login page can open instead of bouncing home.
          localStorage.removeItem("access");
          localStorage.removeItem("refresh");
          localStorage.removeItem("user");
          setUser(null);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    bootstrap();
    return () => {
      cancelled = true;
    };
  }, []);

  const acceptTokens = useCallback(async (data) => {
    localStorage.setItem("access", data.access);
    localStorage.setItem("refresh", data.refresh);
    if (data.user) localStorage.setItem("user", JSON.stringify(data.user));
    setUser(data.user);
    return data.user;
  }, []);

  const login = useCallback(
    async (email, password) => {
      try {
        const { data } = await client.post("/auth/login/", { email, password });
        return acceptTokens(data);
      } catch (err) {
        // A dropped mobile connection has no HTTP response. Retry once.
        if (err?.response) throw err;
        const { data } = await client.post("/auth/login/", { email, password });
        return acceptTokens(data);
      }
    },
    [acceptTokens],
  );

  const register = useCallback(
    async (payload) => {
      await client.post("/auth/register/", payload);
      try {
        return await login(payload.email, payload.password);
      } catch (err) {
        const e = new Error("ACCOUNT_CREATED_LOGIN_FAILED");
        e.cause = err;
        throw e;
      }
    },
    [login],
  );

  const logout = useCallback(() => {
    localStorage.removeItem("access");
    localStorage.removeItem("refresh");
    localStorage.removeItem("user");
    try {
      sessionStorage.removeItem("zad_sessions_cache_v1");
      Object.keys(sessionStorage)
        .filter((k) => k.startsWith("zad_sessions_cache_v1_"))
        .forEach((k) => sessionStorage.removeItem(k));
    } catch {
      /* ignore */
    }
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    const res = await client.get("/auth/me/");
    setUser(res.data);
    localStorage.setItem("user", JSON.stringify(res.data));
    return res.data;
  }, []);

  const value = useMemo(
    () => ({ user, loading, login, register, logout, refreshUser, acceptTokens }),
    [user, loading, login, register, logout, refreshUser, acceptTokens],
  );

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
