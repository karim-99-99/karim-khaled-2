import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { postAuthPath } from "../auth/postAuth";
import { useAuth } from "../auth/AuthContext";
import TelegramLoginButton from "../components/TelegramLoginButton";
import "../styles/auth-exact.css";

export default function Login() {
  const { login, user, loading } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Medium #38: already signed-in users go home.
  if (!loading && user) {
    return <Navigate to={postAuthPath(user)} replace />;
  }

  async function submit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const u = await login(email.trim().toLowerCase(), password);
      navigate(postAuthPath(u));
    } catch (err) {
      const detail = err?.response?.data?.detail;
      const status = err?.response?.status;
      if (status === 401) {
        setError("كلمة المرور غير صحيحة");
      } else if (typeof detail === "string" && detail.includes("إيقاف")) {
        setError(detail);
      } else {
        setError("الموقع مشغول الآن، جرّب بعد دقيقة");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-exact">
      <div className="auth-panel card form-card">
        <h2>تسجيل الدخول</h2>

        <TelegramLoginButton
          label="المتابعة عبر تيليجرام"
          onSuccess={(u) => navigate(postAuthPath(u))}
        />

        <div className="auth-or">
          <i />
          أو بالبريد
          <i />
        </div>

        <form onSubmit={submit}>
          <div className="form-group">
            <label htmlFor="login-email">البريد الإلكتروني</label>
            <input
              id="login-email"
              className="form-control"
              type="email"
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              required
            />
          </div>
          <div className="form-group">
            <label htmlFor="login-password">كلمة المرور</label>
            <input
              id="login-password"
              className="form-control"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowPassword((v) => !v)}>
              {showPassword ? "إخفاء كلمة المرور" : "إظهار كلمة المرور"}
            </button>
          </div>
          {error && <div className="error-text">{error}</div>}
          <button className="btn btn-primary btn-block" disabled={busy}>
            {busy ? "…" : "تسجيل الدخول بالبريد"}
          </button>
        </form>

        <p className="auth-foot">
          <Link to="/forgot-password">نسيت كلمة المرور؟</Link>
        </p>

        <p className="auth-foot">
          ليس لديك حساب؟{" "}
          <Link to="/register">إنشاء حساب</Link>
        </p>
      </div>
    </div>
  );
}
