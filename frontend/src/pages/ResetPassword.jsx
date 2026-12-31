import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import client from "../api/client";
import "../styles/auth-exact.css";

export default function ResetPassword() {
  const [params] = useSearchParams();
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const res = await client.post("/auth/password-reset/confirm/", {
        uid: params.get("uid") || "",
        token: params.get("token") || "",
        new_password: password,
      });
      setMessage(res.data?.detail || "تم تغيير كلمة المرور.");
    } catch (err) {
      setError(err?.response?.data?.detail || "رابط إعادة التعيين غير صالح");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-exact">
      <div className="auth-panel card form-card">
        <h2>تعيين كلمة مرور جديدة</h2>
        <form onSubmit={submit}>
          <div className="form-group">
            <label>كلمة المرور الجديدة</label>
            <input
              className="form-control"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              minLength={6}
              required
            />
          </div>
          {error && <div className="error-text">{error}</div>}
          {message && <p className="auth-sub">{message}</p>}
          <button className="btn btn-primary btn-block" disabled={busy}>
            {busy ? "…" : "حفظ كلمة المرور"}
          </button>
        </form>
        <p className="auth-foot">
          <Link to="/login">تسجيل الدخول</Link>
        </p>
      </div>
    </div>
  );
}
