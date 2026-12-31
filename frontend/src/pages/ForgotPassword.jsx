import { useState } from "react";
import { Link } from "react-router-dom";
import client from "../api/client";
import "../styles/auth-exact.css";

export default function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);

  async function requestReset(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const res = await client.post("/auth/password-reset/", {
        email: email.trim().toLowerCase(),
      });
      setMessage(res.data?.detail || "إذا كان الحساب موجودًا، أرسلنا تعليمات إعادة التعيين.");
      setSent(true);
    } catch {
      setError("الموقع مشغول الآن، جرّب بعد دقيقة");
    } finally {
      setBusy(false);
    }
  }

  async function confirmCode(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const res = await client.post("/auth/password-reset/confirm/", {
        email: email.trim().toLowerCase(),
        code: code.trim(),
        new_password: password,
      });
      setMessage(res.data?.detail || "تم تغيير كلمة المرور.");
    } catch (err) {
      setError(err?.response?.data?.detail || "تعذّر تغيير كلمة المرور");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-exact">
      <div className="auth-panel card form-card">
        <h2>نسيت كلمة المرور؟</h2>
        <p className="auth-sub">نرسل رابطًا على البريد، أو كودًا على تيليجرام إذا كان الحساب مربوطًا.</p>
        <form onSubmit={requestReset}>
          <div className="form-group">
            <label>البريد الإلكتروني</label>
            <input
              className="form-control"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoCapitalize="none"
              required
            />
          </div>
          <button className="btn btn-primary btn-block" disabled={busy}>
            {busy ? "…" : "إرسال تعليمات التعيين"}
          </button>
        </form>

        {sent && (
          <form onSubmit={confirmCode} style={{ marginTop: 18 }}>
            <div className="form-group">
              <label>كود تيليجرام</label>
              <input
                className="form-control"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                inputMode="numeric"
              />
            </div>
            <div className="form-group">
              <label>كلمة المرور الجديدة</label>
              <input
                className="form-control"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                minLength={6}
              />
            </div>
            <button className="btn btn-primary btn-block" disabled={busy || !code || !password}>
              تعيين كلمة المرور بالكود
            </button>
          </form>
        )}

        {message && <p className="auth-sub">{message}</p>}
        {error && <div className="error-text">{error}</div>}
        <p className="auth-foot">
          <Link to="/login">العودة لتسجيل الدخول</Link>
        </p>
      </div>
    </div>
  );
}
