import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import client from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { postAuthPath } from "../auth/postAuth";
import "../styles/auth-exact.css";

const SA_REGIONS = [
  "الرياض",
  "مكة المكرمة",
  "المدينة المنورة",
  "القصيم",
  "الشرقية",
  "عسير",
  "تبوك",
  "حائل",
  "الحدود الشمالية",
  "جازان",
  "نجران",
  "الباحة",
  "الجوف",
];

export default function CompleteProfile() {
  const { user, loading, refreshUser } = useAuth();
  const navigate = useNavigate();
  const parts = String(user?.full_name || "").trim().split(/\s+/);
  const [form, setForm] = useState({
    first_name: parts[0] || "",
    middle_name: parts.length >= 3 ? parts[1] : "",
    last_name: parts.length >= 3 ? parts.slice(2).join(" ") : parts.slice(1).join(" "),
    phone: user?.phone || "",
    guardian_phone: "",
    region: user?.region || "",
    city: user?.city || "",
    school_name: user?.school_name || "",
    school_type: user?.school_type || "",
    gender: user?.gender || "",
  });
  const [agreed, setAgreed] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (!loading && !user) return <Navigate to="/login" replace />;
  if (!loading && user && user.profile_complete !== false) {
    return <Navigate to={postAuthPath(user)} replace />;
  }

  function set(key, value) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function submit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await client.post("/auth/complete-profile/", {
        ...form,
        terms_accepted: agreed,
      });
      const next = await refreshUser();
      navigate(postAuthPath(next), { replace: true });
    } catch (err) {
      const data = err?.response?.data || {};
      const first = Object.values(data)[0];
      setError(Array.isArray(first) ? first.join(" ") : String(first || "تعذّر حفظ البيانات"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-exact">
      <div className="auth-panel card form-card">
        <h2>أكمل بياناتك</h2>
        <p className="auth-sub">البيانات دي مطلوبة مرة واحدة قبل فتح صفحات الطالب.</p>
        <form onSubmit={submit}>
          <div className="form-row-2">
            <div className="form-group">
              <label>الاسم الأول *</label>
              <input className="form-control" value={form.first_name} onChange={(e) => set("first_name", e.target.value)} required />
            </div>
            <div className="form-group">
              <label>الاسم الأوسط *</label>
              <input className="form-control" value={form.middle_name} onChange={(e) => set("middle_name", e.target.value)} required />
            </div>
            <div className="form-group">
              <label>اسم العائلة *</label>
              <input className="form-control" value={form.last_name} onChange={(e) => set("last_name", e.target.value)} required />
            </div>
          </div>
          <div className="form-group">
            <label>رقم الجوال *</label>
            <input className="form-control" value={form.phone} onChange={(e) => set("phone", e.target.value)} placeholder="5X XXX XXXX" dir="ltr" required />
          </div>
          <div className="form-group">
            <label>رقم جوال ولي الأمر (اختياري)</label>
            <input className="form-control" value={form.guardian_phone} onChange={(e) => set("guardian_phone", e.target.value)} dir="ltr" />
          </div>
          <div className="form-group">
            <label>المنطقة *</label>
            <select className="form-control" value={form.region} onChange={(e) => set("region", e.target.value)} required>
              <option value="">اختر المنطقة</option>
              {SA_REGIONS.map((region) => (
                <option key={region} value={region}>{region}</option>
              ))}
            </select>
          </div>
          <div className="form-group">
            <label>المدينة *</label>
            <input className="form-control" value={form.city} onChange={(e) => set("city", e.target.value)} required />
          </div>
          <div className="form-group">
            <label>اسم المدرسة *</label>
            <input className="form-control" value={form.school_name} onChange={(e) => set("school_name", e.target.value)} required />
          </div>
          <div className="form-group">
            <label>نوع المدرسة *</label>
            <select className="form-control" value={form.school_type} onChange={(e) => set("school_type", e.target.value)} required>
              <option value="">اختر نوع المدرسة</option>
              <option value="government">حكومية</option>
              <option value="private">أهلية</option>
            </select>
          </div>
          <div className="form-group">
            <label>الجنس *</label>
            <select className="form-control" value={form.gender} onChange={(e) => set("gender", e.target.value)} required>
              <option value="">اختر الجنس</option>
              <option value="male">ذكر</option>
              <option value="female">أنثى</option>
            </select>
          </div>
          <label className="consent-row">
            <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
            <span>أوافق على الشروط وسياسة الخصوصية وسياسة الاسترداد.</span>
          </label>
          {error && <div className="error-text">{error}</div>}
          <button className="btn btn-primary btn-block" disabled={busy}>
            {busy ? "…" : "حفظ والمتابعة"}
          </button>
        </form>
      </div>
    </div>
  );
}
