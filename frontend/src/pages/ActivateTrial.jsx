import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import client from "../api/client";
import { needsTrialActivation } from "../auth/postAuth";
import { useAuth } from "../auth/AuthContext";
import { telegramHref } from "../legal/business";
import "../styles/activate-trial.css";

const TG = "https://t.me/MARAMEDU0";
const PERKS = [
  "حصص مباشرة مع معلمك في كل المواد",
  "تجميعات الحصص خلال الأسبوع",
  "مهام يومية بعد كل حصة",
  "بدون ما تدفع أي شي",
];
const GOLD = [
  "الحصص المباشرة مع المدرس في مجموعة صغيرة",
  "تسجيلات الحصص المباشرة في المواد الأربع",
  "بنك تجميعات مع الحلول والشرح",
  "اختبارات المحاكاة وتقارير النتائج",
  "متابعة مستواك أولاً بأول",
  "مجموعة واتساب وتواصل مباشر مع المدرسين",
  "متابعة المدرس للنتائج والواجبات",
  "اختبارات يضعها المدرس للمجموعة",
];
const SILVER = [
  "محتوى مسجّل تذاكره في أي وقت",
  "تسجيلات الحصص المباشرة في المواد الأربع",
  "بنك تجميعات مع الحلول والشرح",
  "اختبارات المحاكاة وتقارير النتائج",
  "متابعة مستواك أولاً بأول",
];

export default function ActivateTrial() {
  const { user, refreshUser } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(Boolean(user?.billing?.trial_requested));
  const [err, setErr] = useState("");

  if (!user) return <Navigate to="/login" replace />;
  if (!needsTrialActivation(user) && user.billing?.trial_active) {
    return <Navigate to="/" replace />;
  }

  async function activate() {
    setBusy(true);
    setErr("");
    try {
      await client.post("/subscription/trial/request/");
      await refreshUser();
      setDone(true);
    } catch (e) {
      setErr(e.response?.data?.detail || "تعذّر تسجيل طلب الأسبوع المجاني");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="act-page">
      <div className="act-hero">
        <div>
          <div className="act-badge">حسابك جاهز</div>
          <h1>
            أهلاً فيك في مرام
            <br />
            <span>باقي خطوة وحدة</span>
          </h1>
          <p className="act-lead">
            فعّل أسبوعك المجاني الحين، واحضر الحصص المباشرة وحل المهام قبل ما تدفع أي شي.
          </p>
          <div className="act-photo" aria-hidden="true">
            <div className="shadow" />
            <div className="frame">
              <img src="/maram-hero-students.jpg" alt="" />
            </div>
            <div className="act-chip a">
              7 أيام مجاناً
              <small style={{ display: "block", fontWeight: 600, color: "#4a6380" }}>بدون بطاقة</small>
            </div>
            <div className="act-chip b">طالب أو طالبة؟ لك مجموعتك</div>
          </div>
          <div className="act-actions">
            <button type="button" className="act-primary" disabled={busy} onClick={activate}>
              {busy ? "…" : "فعّل الأسبوع المجاني"}
            </button>
            <a className="act-tg" href={TG} target="_blank" rel="noreferrer">
              استفسار؟ كلّم الدعم الفني
            </a>
            {err ? <p className="error-text">{err}</p> : null}
          </div>
          <div className="act-perks-label">وش تاخذ في أسبوعك المجاني؟</div>
          <div className="act-perks">
            {PERKS.map((t) => (
              <div className="act-perk" key={t}>
                <i>✓</i>
                {t}
              </div>
            ))}
          </div>
        </div>
        <div className="act-photo desk-only" hidden />
      </div>

      <section className="act-plans" id="plans">
        <div className="act-plans-head">
          <small>مرام التحصيلي</small>
          <h2>الأسعار والباقات</h2>
          <div className="act-notes">
            <span>✓ دفع آمن</span>
            <span>✓ لا تتجدد تلقائياً</span>
            <span>✓ تُفعّل فور الدفع</span>
          </div>
        </div>
        <div className="act-grid">
          <div className="pck gold">
            <span className="tag">الأكثر طلباً</span>
            <h3>الباقة الذهبية</h3>
            <div className="sub">حصص مباشرة ومتابعة كاملة مع المدرسين</div>
            <div className="price">
              <strong>990</strong>
              <span>ريال</span>
              <s style={{ color: "#f7a1a1" }}>1500 ريال</s>
            </div>
            <div className="inst">
              أو قسّطها على <span style={{ color: "#fde047" }}>3 دفعات</span> ×{" "}
              <span style={{ color: "#fde047" }}>330 ريال</span>
            </div>
            <ul>
              {GOLD.map((t) => (
                <li key={t}>✓ {t}</li>
              ))}
            </ul>
            <Link className="go" to="/subscription">
              اشترك الآن ←
            </Link>
          </div>
          <div className="pck silver">
            <span className="tag">قريباً</span>
            <h3>الباقة الفضية</h3>
            <div className="sub">للمذاكرة الذاتية بالمحتوى المسجّل</div>
            <div className="price">
              <strong>190</strong>
              <span>ريال</span>
            </div>
            <ul>
              {SILVER.map((t) => (
                <li key={t}>✓ {t}</li>
              ))}
            </ul>
            <span className="go">قريباً</span>
          </div>
        </div>
        <div className="act-custom">
          <div>
            <div style={{ fontSize: 13, fontWeight: 800, color: "#156eb0" }}>باقة مخصصة</div>
            <div style={{ fontSize: 19, fontWeight: 800, margin: "2px 0 10px" }}>
              تحتاج شي مختلف؟ نصمم لك باقتك الخاصة
            </div>
          </div>
          <a href={telegramHref("أحتاج باقة مخصصة")} target="_blank" rel="noreferrer">
            تواصل معنا
          </a>
        </div>
      </section>

      {done ? (
        <div className="act-overlay" role="dialog" aria-label="تم تفعيل الأسبوع المجاني">
          <div className="act-modal">
            <div className="ok">
              <span>✓</span>
            </div>
            <h2>مبروك!</h2>
            <div className="blue">فعّلت أسبوعك المجاني</div>
            <p>بيتواصل معك الدعم الفني قريب لتأكيد مواعيدك وبداية الدورة.</p>
            <button type="button" className="btn-ok" onClick={() => navigate("/")}>
              حسناً
            </button>
            <a className="tg" href={TG} target="_blank" rel="noreferrer">
              تواصل مع الدعم الفني الحين
            </a>
          </div>
        </div>
      ) : null}
    </div>
  );
}
