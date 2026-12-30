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
      const arabicDetail =
        typeof detail === "string" && /[\u0600-\u06FF]/.test(detail) ? detail : "";
      const contentType = String(err?.response?.headers?.["content-type"] || "");
      if (!err?.response || !contentType.includes("application/json")) {
        setError("تعذّر الاتصال بالسيرفر. انتظر قليلاً ثم أعد المحاولة.");
      } else if (arabicDetail) {
        setError(arabicDetail);
      } else {
        setError("البريد الإلكتروني أو كلمة المرور غير صحيحة");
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
            <label>البريد الإلكتروني</label>
            <input
              className="form-control"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              required
            />
          </div>
          <div className="form-group">
            <label>كلمة المرور</label>
            <input
              className="form-control"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          {error && <div className="error-text">{error}</div>}
          <button className="btn btn-primary btn-block" disabled={busy}>
            {busy ? "…" : "تسجيل الدخول بالبريد"}
          </button>
        </form>

        <p className="auth-foot">
          ليس لديك حساب؟{" "}
          <Link to="/register">إنشاء حساب</Link>
        </p>
      </div>
    </div>
  );
}
