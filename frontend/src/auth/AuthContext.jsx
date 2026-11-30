import { createContext, useContext, useEffect, useState } from "react";
import client from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = localStorage.getItem("access") || localStorage.getItem("refresh");
    if (!token) {
      setLoading(false);
      return;
    }
    const cached = localStorage.getItem("user");
    if (cached) {
      try {
        setUser(JSON.parse(cached));
        // Paint with the saved account immediately. /auth/me refreshes it in the background
        // instead of holding every page on a cold Render/Neon round trip.
        setLoading(false);
      } catch {
        localStorage.removeItem("user");
      }
    }
    client
      .get("/auth/me/")
      .then((res) => {
        setUser(res.data);
        localStorage.setItem("user", JSON.stringify(res.data));
      })
      .catch((err) => {
        if (err?.response?.status === 401) {
          localStorage.removeItem("access");
          localStorage.removeItem("refresh");
          localStorage.removeItem("user");
          setUser(null);
        }
      })
      .finally(() => setLoading(false));
  }, []);

  async function acceptTokens(data) {
    localStorage.setItem("access", data.access);
    localStorage.setItem("refresh", data.refresh);
    if (data.user) localStorage.setItem("user", JSON.stringify(data.user));
    setUser(data.user);
    return data.user;
  }

  async function login(email, password) {
    const { data } = await client.post("/auth/login/", { email, password });
    return acceptTokens(data);
  }

  async function register(payload) {
    await client.post("/auth/register/", payload);
    try {
      return await login(payload.email, payload.password);
    } catch (err) {
      const e = new Error("ACCOUNT_CREATED_LOGIN_FAILED");
      e.cause = err;
      throw e;
    }
  }

  function logout() {
    localStorage.removeItem("access");
    localStorage.removeItem("refresh");
    localStorage.removeItem("user");
    setUser(null);
  }

  async function refreshUser() {
    const res = await client.get("/auth/me/");
    setUser(res.data);
    return res.data;
  }

  return (
    <AuthContext.Provider
      value={{ user, loading, login, register, logout, refreshUser, acceptTokens }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
