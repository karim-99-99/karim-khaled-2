import { useEffect, useState } from "react";
import client from "../api/client";
import { useAuth } from "../auth/AuthContext";

const ROLE_LABEL = {
  student: "طالب",
  teacher: "مدرس",
  admin: "مدير",
};

const GENDER_LABEL = {
  male: "ذكر",
  female: "أنثى",
};

export default function Profile() {
  const { user, refreshUser } = useAuth();
  const [form, setForm] = useState({
    full_name: "",
    phone: "",
    guardian_phone: "",
    gender: "",
    region: "",
    city: "",
    school_name: "",
    school_type: "",
  });
  const [profileMsg, setProfileMsg] = useState("");
  const [profileErr, setProfileErr] = useState("");
  const [profileBusy, setProfileBusy] = useState(false);

  const [passwords, setPasswords] = useState({
    old_password: "",
    new_password: "",
    new_password_confirm: "",
  });
  const [passMsg, setPassMsg] = useState("");
  const [passErr, setPassErr] = useState("");
  const [passBusy, setPassBusy] = useState(false);

  const [subscription, setSubscription] = useState(null);
  const [parentLink, setParentLink] = useState(null);

  useEffect(() => {
    if (!user) return;
    setForm({
      full_name: user.full_name || "",
      phone: user.phone || "",
      guardian_phone: user.guardian_phone || "",
      gender: user.gender || "",
      region: user.region || "",
      city: user.city || "",
      school_name: user.school_name || "",
      school_type: user.school_type || "",
    });
  }, [user]);

  useEffect(() => {
    if (user?.role === "student") {
      client
        .get("/subscription/")
        .then((res) => setSubscription(res.data))
        .catch(() => setSubscription(null));
      client
        .get("/auth/parent-link/")
        .then((res) => setParentLink(res.data))
        .catch(() => setParentLink(null));
    }
  }, [user]);

  function setField(k, v) {
    setForm((f) => ({ ...f, [k]: v }));
  }

  async function saveProfile(e) {
    e.preventDefault();
    setProfileMsg("");
    setProfileErr("");
    setProfileBusy(true);
    try {
      await client.patch("/auth/me/", {
        full_name: form.full_name.trim(),
        phone: form.phone.trim(),
        guardian_phone: form.guardian_phone.trim(),
        gender: form.gender,
        region: form.region,
        city: form.city.trim(),
        school_name: form.school_name.trim(),
        school_type: form.school_type,
      });
      await refreshUser();
      setProfileMsg("تم حفظ بيانات الملف الشخصي");
    } catch (err) {
      const data = err.response?.data || {};
      const parts = [];
      for (const [k, v] of Object.entries(data)) {
        parts.push(Array.isArray(v) ? v.join(" ") : String(v));
      }
      setProfileErr(parts.join(" ") || "تعذّر حفظ البيانات");
    } finally {
      setProfileBusy(false);
    }
  }

  async function changePassword(e) {
    e.preventDefault();
    setPassMsg("");
    setPassErr("");
    setPassBusy(true);
    try {
      await client.post("/auth/change-password/", passwords);
      setPassMsg("تم تغيير كلمة المرور بنجاح");
      setPasswords({
        old_password: "",
        new_password: "",
        new_password_confirm: "",
      });
    } catch (err) {
      const data = err.response?.data || {};
      const parts = [];
      for (const [k, v] of Object.entries(data)) {
        parts.push(Array.isArray(v) ? v.join(" ") : String(v));
      }
      setPassErr(parts.join(" ") || "تعذّر تغيير كلمة المرور");
    } finally {
      setPassBusy(false);
    }
  }

  if (!user) return <div className="spinner">جاري التحميل…</div>;

  const sub = subscription?.subscription;
  const subActive = subscription?.status === "active" || user.has_active_subscription;

  return (
    <div>
      <h1 style={{ fontSize: 28, marginBottom: 8 }}>الملف الشخصي</h1>
      <p style={{ color: "var(--text-muted)", marginBottom: 24 }}>
        عرض بيانات حسابك وتغيير كلمة المرور
      </p>

      <div className="card" style={{ padding: 20, marginBottom: 20 }}>
        <h2 style={{ fontSize: 18, marginBottom: 16 }}>بيانات الحساب</h2>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
            gap: 14,
            marginBottom: 8,
          }}
        >
          <Info label="الاسم" value={user.full_name} />
          <Info label="البريد" value={user.email} />
          <Info label="رقم الجوال" value={user.phone || "—"} />
          {user.role === "student" ? <Info label="المنطقة" value={user.region || "—"} /> : null}
          {user.role === "student" ? <Info label="المدينة" value={user.city || "—"} /> : null}
          {user.role === "student" ? <Info label="المدرسة" value={user.school_name || "—"} /> : null}
          <Info label="الجنس" value={GENDER_LABEL[user.gender] || "—"} />
          <Info label="الدور" value={ROLE_LABEL[user.role] || user.role} />
          {user.role === "teacher" && (
            <Info label="المادة" value={user.taught_subject_name || "—"} />
          )}
          <Info
            label="تاريخ التسجيل"
            value={
              user.created_at
                ? new Date(user.created_at).toLocaleString("ar-EG", {
                    dateStyle: "medium",
                    timeStyle: "short",
                  })
                : "—"
            }
          />
          {user.role === "student" && (
            <Info
              label="الاشتراك"
              value={
                user.billing?.access_message
                  ? user.billing.access_message
                  : subActive
                    ? "الاشتراك نشط"
                    : "غير مشترك"
              }
            />
          )}
        </div>
      </div>

      {user.role === "student" && parentLink && (
        <div className="card" style={{ padding: 20, marginBottom: 20 }}>
          <h2 style={{ fontSize: 18, marginBottom: 8 }}>ربط ولي الأمر بتليجرام</h2>
          <p style={{ color: "var(--text-muted)", marginBottom: 12, fontSize: 14 }}>
            افتح الرابط من هاتف ولي الأمر أو أرسل له الكود ليربط حسابه ببوت مرام ويستلم تقارير الحصص.
          </p>
          <div style={{ display: "grid", gap: 10, marginBottom: 12 }}>
            <div style={{ display: "flex", alignItems: "flex-end", gap: 8, flexWrap: "wrap" }}>
              <div style={{ flex: "1 1 8rem" }}>
                <Info label="كود الربط" value={parentLink.code} />
              </div>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => {
                  if (parentLink.code) navigator.clipboard?.writeText(parentLink.code);
                }}
              >
                نسخ
              </button>
            </div>
            <div>
              <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 4 }}>رابط البوت</div>
              {String(parentLink.url || "").startsWith("http") ? (
                <a href={parentLink.url} target="_blank" rel="noreferrer" className="btn btn-primary">
                  افتح رابط البوت
                </a>
              ) : (
                <code style={{ fontWeight: 700 }}>{parentLink.url}</code>
              )}
            </div>
            <Info
              label="الحالة"
              value={
                parentLink.linked_count > 0
                  ? `مربوط (${parentLink.linked_count})`
                  : "غير مربوط بعد"
              }
            />
          </div>
          {(parentLink.parents || []).length > 0 && (
            <ul style={{ margin: 0, paddingInlineStart: 18 }}>
              {parentLink.parents.map((p) => (
                <li key={p.id}>{p.display_name || p.username || `#${p.id}`}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {user?.role === "student" && !user?.guardian_phone ? <p className="banner">رقم ولي الأمر ناقص</p> : null}
      <form className="card" style={{ padding: 20, marginBottom: 20 }} onSubmit={saveProfile}>
        <h2 style={{ fontSize: 18, marginBottom: 16 }}>تعديل البيانات</h2>
        <div className="form-group">
          <label>الاسم الكامل</label>
          <input
            className="form-control"
            value={form.full_name}
            onChange={(e) => setField("full_name", e.target.value)}
            required
          />
        </div>
        <div className="form-group">
          <label htmlFor="profile-phone">رقم الجوال</label>
          <div className="phone-row">
            <span className="phone-cc" dir="ltr">+966</span>
            <input
              id="profile-phone"
              className="form-control"
              type="tel"
              inputMode="numeric"
              autoComplete="tel"
              value={form.phone}
              onChange={(e) => setField("phone", e.target.value)}
              placeholder="5X XXX XXXX"
              dir="ltr"
            />
          </div>
        </div>
        {user?.role === "student" ? (
          <>
            <div className="form-group">
              <label htmlFor="profile-guardian">جوال ولي الأمر</label>
              <input
                id="profile-guardian"
                className="form-control"
                type="tel"
                inputMode="numeric"
                value={form.guardian_phone}
                onChange={(e) => setField("guardian_phone", e.target.value)}
                placeholder="5X XXX XXXX"
                dir="ltr"
              />
            </div>
            <div className="form-group">
              <label htmlFor="profile-region">المنطقة</label>
              <input id="profile-region" className="form-control" value={form.region} onChange={(e) => setField("region", e.target.value)} />
            </div>
            <div className="form-group">
              <label htmlFor="profile-city">المدينة</label>
              <input id="profile-city" className="form-control" value={form.city} onChange={(e) => setField("city", e.target.value)} />
            </div>
            <div className="form-group">
              <label htmlFor="profile-school">المدرسة</label>
              <input id="profile-school" className="form-control" value={form.school_name} onChange={(e) => setField("school_name", e.target.value)} />
            </div>
            <div className="form-group">
              <label htmlFor="profile-school-type">نوع المدرسة</label>
              <select id="profile-school-type" className="form-control" value={form.school_type} onChange={(e) => setField("school_type", e.target.value)}>
                <option value="">اختر</option>
                <option value="government">حكومية</option>
                <option value="private">أهلية</option>
              </select>
            </div>
          </>
        ) : null}
        <div className="form-group">
          <label>الجنس</label>
          <div style={{ display: "flex", gap: 16 }}>
            <label style={{ fontWeight: 400 }}>
              <input
                type="radio"
                checked={form.gender === "male"}
                onChange={() => setField("gender", "male")}
              />{" "}
              ذكر
            </label>
            <label style={{ fontWeight: 400 }}>
              <input
                type="radio"
                checked={form.gender === "female"}
                onChange={() => setField("gender", "female")}
              />{" "}
              أنثى
            </label>
          </div>
        </div>
        <p style={{ fontSize: 13, color: "var(--text-muted)", marginBottom: 12 }}>
          البريد الإلكتروني: <strong>{user.email}</strong> (لا يمكن تغييره من هنا)
        </p>
        {profileErr && <div className="error-text">{profileErr}</div>}
        {profileMsg && (
          <div style={{ color: "var(--success, #059669)", marginBottom: 12, fontSize: 14 }}>
            {profileMsg}
          </div>
        )}
        <button className="btn btn-primary" disabled={profileBusy}>
          {profileBusy ? "…" : "حفظ التعديلات"}
        </button>
      </form>

      <form className="card" style={{ padding: 20 }} onSubmit={changePassword}>
        <h2 style={{ fontSize: 18, marginBottom: 16 }}>تغيير كلمة المرور</h2>
        <div className="form-group">
          <label>كلمة المرور الحالية *</label>
          <input
            className="form-control"
            type="password"
            value={passwords.old_password}
            onChange={(e) =>
              setPasswords((p) => ({ ...p, old_password: e.target.value }))
            }
            required
            autoComplete="current-password"
          />
        </div>
        <div className="form-group">
          <label>كلمة المرور الجديدة *</label>
          <input
            className="form-control"
            type="password"
            value={passwords.new_password}
            onChange={(e) =>
              setPasswords((p) => ({ ...p, new_password: e.target.value }))
            }
            required
            minLength={6}
            autoComplete="new-password"
          />
        </div>
        <div className="form-group">
          <label>تأكيد كلمة المرور الجديدة *</label>
          <input
            className="form-control"
            type="password"
            value={passwords.new_password_confirm}
            onChange={(e) =>
              setPasswords((p) => ({
                ...p,
                new_password_confirm: e.target.value,
              }))
            }
            required
            minLength={6}
            autoComplete="new-password"
          />
        </div>
        {passErr && <div className="error-text">{passErr}</div>}
        {passMsg && (
          <div style={{ color: "var(--success, #059669)", marginBottom: 12, fontSize: 14 }}>
            {passMsg}
          </div>
        )}
        <button className="btn btn-primary" disabled={passBusy}>
          {passBusy ? "…" : "تغيير كلمة المرور"}
        </button>
      </form>
    </div>
  );
}

function Info({ label, value }) {
  return (
    <div>
      <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 4 }}>
        {label}
      </div>
      <div style={{ fontWeight: 600 }}>{value}</div>
    </div>
  );
}
