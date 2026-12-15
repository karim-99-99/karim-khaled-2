import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import client from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { BUSINESS, telegramHref } from "../legal/business";
import Price, { CurrencyLabel } from "../components/Price";
import { PLAN_FEATURES, fetchPlans, formatPriceText } from "../utils/plans";

const DEFAULT_TRIAL_TG_TEXT = "الرجاء تفعيل الاشتراك المجاني";
const PAYMENTS_COMING_SOON = "جاري تفعيل هذه الخاصية قريباً";

/** Bank / card only — Vodafone Cash and e-wallets removed. */
const METHODS = [{ id: "card", label: "حساب بنكي / بطاقة (مدى · فيزا · ماستركارد)" }];
const PLAN_AR = { gold: "الذهبية", silver: "الفضية", monthly: "شهرية", quarterly: "فصلية", yearly: "سنوية" };

const STATUS_AR = {
  scheduled: "مجدول",
  open: "بانتظار الدفع",
  paid: "مدفوع",
  void: "ملغى",
  draft: "مسودة",
};

export default function Subscription() {
  const { refreshUser } = useAuth();
  const [state, setState] = useState(null);
  const [catalog, setCatalog] = useState(null);
  const [plan, setPlan] = useState("gold");
  const [method, setMethod] = useState("card");
  const [payMode, setPayMode] = useState("installments");
  const [agreed, setAgreed] = useState(false);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [instBusy, setInstBusy] = useState(null);
  const [offerBusy, setOfferBusy] = useState(null);
  const [trialBusy, setTrialBusy] = useState(false);
  const [trialStep, setTrialStep] = useState(null); // null | "congrats" | "telegram"

  function load() {
    client.get("/subscription/").then((res) => setState(res.data));
  }
  useEffect(() => {
    load();
    fetchPlans()
      .then(setCatalog)
      .catch(() => setCatalog({ plans: [], currency: "" }));
  }, []);

  const plans = catalog?.plans || [];
  const selected = plans.find((p) => p.id === plan) || null;
  const billing = state?.billing;
  const installments = billing?.installments || [];
  const offers = billing?.offers || [];
  const showInstallments = billing?.exists && installments.length > 0;
  const hideLegacyCheckout = showInstallments && payMode !== "full";
  const canRequestTrial = Boolean(billing?.can_request_trial) && !billing?.trial_active;
  const trialRequested = Boolean(billing?.trial_requested) && !billing?.trial_active;
  const trialTgText = billing?.telegram_text || DEFAULT_TRIAL_TG_TEXT;
  const trialTgHref = telegramHref(trialTgText);
  const paymentsEnabled =
    state?.payments_enabled ?? catalog?.payments_enabled ?? false;
  const paymentsMessage =
    state?.payments_message || catalog?.payments_message || PAYMENTS_COMING_SOON;

  async function requestFreeTrial() {
    setTrialBusy(true);
    setMsg("");
    try {
      const { data } = await client.post("/subscription/trial/request/");
      if (data.billing) setState((s) => ({ ...(s || {}), billing: data.billing }));
      setTrialStep("congrats");
      setMsg("تم تفعيل الأسبوع المجاني");
      await refreshUser();
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر تسجيل طلب الأسبوع المجاني");
    } finally {
      setTrialBusy(false);
    }
  }

  function continueToTelegram() {
    setTrialStep("telegram");
  }

  async function checkout() {
    if (!paymentsEnabled) {
      setMsg(paymentsMessage);
      return;
    }
    if (!agreed) {
      setMsg("يلزم الموافقة على الشروط وسياسة الاسترداد قبل الدفع.");
      return;
    }
    setBusy(true);
    setMsg("");
    try {
      const body = { plan, method: "card" };
      if (plan === "gold" && payMode === "full") {
        body.pay_mode = "full";
      }
      const { data } = await client.post("/subscription/checkout/", body);
      if (data.pay_url) {
        window.location.href = data.pay_url;
        return;
      }
      setMsg(data.note || "تم التفعيل");
      if (data.billing) setState((s) => ({ ...(s || {}), billing: data.billing }));
      await refreshUser();
      load();
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر إتمام الدفع");
    } finally {
      setBusy(false);
    }
  }

  async function payInstallment(number) {
    if (!paymentsEnabled) {
      setMsg(paymentsMessage);
      return;
    }
    setInstBusy(number);
    setMsg("");
    try {
      const { data } = await client.post("/subscription/installments/open/", { number });
      if (data.pay_url) {
        window.location.href = data.pay_url;
        return;
      }
      setMsg(data.detail || paymentsMessage);
      if (data.billing) setState((s) => ({ ...(s || {}), billing: data.billing }));
      await refreshUser();
    } catch (e) {
      setMsg(e.response?.data?.detail || paymentsMessage);
      if (e.response?.data?.billing) {
        setState((s) => ({ ...(s || {}), billing: e.response.data.billing }));
      }
    } finally {
      setInstBusy(null);
    }
  }

  async function payOffer(offerId) {
    if (!paymentsEnabled) {
      setMsg(paymentsMessage);
      return;
    }
    setOfferBusy(offerId);
    setMsg("");
    try {
      const { data } = await client.post("/subscription/offers/open/", { offer_id: offerId });
      if (data.pay_url) {
        window.location.href = data.pay_url;
        return;
      }
      setMsg(data.detail || paymentsMessage);
      if (data.billing) setState((s) => ({ ...(s || {}), billing: data.billing }));
      await refreshUser();
    } catch (e) {
      setMsg(e.response?.data?.detail || paymentsMessage);
      if (e.response?.data?.billing) {
        setState((s) => ({ ...(s || {}), billing: e.response.data.billing }));
      }
    } finally {
      setOfferBusy(null);
    }
  }

  return (
    <div>
      <h1 style={{ fontSize: 32, marginBottom: 24 }}>اشتراكي</h1>

      {(canRequestTrial || trialRequested || trialStep) && !billing?.trial_active && !state?.active ? (
        <div className="card" style={{ padding: 24, marginBottom: 24, border: "2px solid var(--primary)" }}>
          <h2 style={{ fontSize: 20, marginBottom: 8 }}>الأسبوع المجاني</h2>

          {trialStep === "congrats" ? (
            <>
              <p style={{ fontSize: 16, fontWeight: 700, marginBottom: 8 }}>
                تم تفعيل الأسبوع المجاني
              </p>
              <p style={{ color: "var(--text-muted)", marginBottom: 16 }}>
                الرجاء إرسال رسالة إلى خدمة العملاء لإكمال تفعيل الاشتراك.
              </p>
              <button type="button" className="btn btn-primary" onClick={continueToTelegram}>
                متابعة إلى خدمة العملاء
              </button>
            </>
          ) : trialStep === "telegram" || trialRequested ? (
            <>
              <p style={{ marginBottom: 8 }}>
                أرسل لخدمة العملاء على تيليجرام رسالة تفعيل الأسبوع المجاني.
              </p>
              <a className="btn btn-primary" href={trialTgHref} target="_blank" rel="noreferrer">
                فتح تيليجرام · {DEFAULT_TRIAL_TG_TEXT}
              </a>
              <p style={{ color: "var(--text-muted)", fontSize: 13, marginTop: 12 }}>
                بعد الرسالة، الإدارة تحدد يوم بداية ونهاية الأسبوع المجاني في حسابك.
              </p>
            </>
          ) : (
            <>
              <p style={{ color: "var(--text-muted)", marginBottom: 16 }}>
                طالب جديد؟ فعّل الأسبوع المجاني أولاً، ثم تواصل مع خدمة العملاء لإكمال التفعيل.
              </p>
              <button
                type="button"
                className="btn btn-primary"
                disabled={trialBusy}
                onClick={requestFreeTrial}
              >
                {trialBusy ? "…" : "تفعيل الأسبوع المجاني"}
              </button>
            </>
          )}
        </div>
      ) : null}

      {state?.active && (
        <div className="card" style={{ padding: 24, marginBottom: 24, border: "2px solid var(--success)" }}>
          <h2 style={{ fontSize: 20, marginBottom: 8 }}>الاشتراك نشط</h2>
          <p style={{ color: "var(--text-muted)" }}>الباقة: {PLAN_AR[state.subscription.plan] || state.subscription.plan}</p>
          <p style={{ color: "var(--text-muted)" }}>ينتهي في: {state.subscription.end_date}</p>
          <p style={{ fontWeight: 700, color: "var(--primary)", marginTop: 8 }}>
            متبقي: {state.subscription.days_remaining} يوم
          </p>
          {billing?.trial_active ? (
            <p style={{ marginTop: 8 }}>تجربة مجانية سارية حتى {new Date(billing.trial_ends_at).toLocaleString("ar-EG")}</p>
          ) : null}
          {billing?.content_unlock_frozen ? (
            <p className="banner" style={{ marginTop: 12 }}>
              تم إيقاف فتح الدروس الجديدة بسبب تأخر قسط. المحتوى السابق يبقى متاحاً.
            </p>
          ) : null}
          <p style={{ color: "var(--text-muted)", marginTop: 8, fontSize: 14 }}>
            الاشتراك لا يتجدد تلقائياً. أي باقة جديدة تُضاف بعد تاريخ الانتهاء الحالي.
          </p>
        </div>
      )}

      {!paymentsEnabled && (
        <div className="banner" style={{ marginBottom: 24 }}>
          {paymentsMessage}
        </div>
      )}

      {showInstallments && (
        <div className="card" style={{ padding: 24, marginBottom: 24 }}>
          <h2 style={{ fontSize: 20, marginBottom: 8 }}>أقساط الباقة الذهبية</h2>
          <p style={{ color: "var(--text-muted)", marginBottom: 16, fontSize: 14 }}>
            {billing?.billing_mode === "manual"
              ? "أقساط بمواعيد مخصصة من الإدارة"
              : "3 دفعات × 330 ر.س · بعد التجربة ثم 1 مارس ثم 1 أبريل"}
          </p>
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {installments.map((row) => (
              <div
                key={row.id || row.number}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  gap: 12,
                  alignItems: "center",
                  flexWrap: "wrap",
                  padding: "12px 14px",
                  border: "1px solid var(--border)",
                  borderRadius: 12,
                  background: row.status === "paid" ? "rgba(16,185,129,0.08)" : undefined,
                }}
              >
                <div>
                  <strong>القسط {row.number}</strong>
                  <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
                    {row.amount} {row.currency} · استحقاق {row.due_date}
                    {row.overdue && row.status !== "paid" ? " · متأخر" : ""}
                  </div>
                  <div style={{ fontSize: 13, marginTop: 4 }}>
                    {STATUS_AR[row.status] || row.status}
                  </div>
                </div>
                {row.status === "paid" ? (
                  <span className="badge badge-active">✓ تم</span>
                ) : (
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    disabled={instBusy === row.number}
                    onClick={() => payInstallment(row.number)}
                  >
                    {instBusy === row.number
                      ? "…"
                      : paymentsEnabled
                        ? row.hosted_invoice_url
                          ? "ادفع الآن"
                          : "تجهيز رابط الدفع"
                        : "قريباً"}
                  </button>
                )}
              </div>
            ))}
          </div>
          <div style={{ marginTop: 16 }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => {
                if (!paymentsEnabled) {
                  setMsg(paymentsMessage);
                  return;
                }
                setPayMode(payMode === "full" ? "installments" : "full");
              }}
            >
              {payMode === "full" ? "العودة للأقساط" : "أو ادفع كامل 990 ر.س دفعة واحدة"}
            </button>
          </div>
        </div>
      )}

      {offers.length > 0 && (
        <div className="card" style={{ padding: 24, marginBottom: 24 }}>
          <h2 style={{ fontSize: 20, marginBottom: 8 }}>عروض الدفع</h2>
          <p style={{ color: "var(--text-muted)", marginBottom: 16, fontSize: 14 }}>
            فواتير مخصصة من الإدارة (سداد كامل / حصة / مادة / خصوصي).
          </p>
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {offers.map((row) => (
              <div
                key={row.id}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  gap: 12,
                  alignItems: "center",
                  flexWrap: "wrap",
                  padding: "12px 14px",
                  border: "1px solid var(--border)",
                  borderRadius: 12,
                  background: row.status === "paid" ? "rgba(16,185,129,0.08)" : undefined,
                }}
              >
                <div>
                  <strong>{row.title || row.kind_label || row.kind}</strong>
                  <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
                    {row.amount} {row.currency}
                    {row.due_date ? ` · استحقاق ${row.due_date}` : ""}
                  </div>
                  <div style={{ fontSize: 13, marginTop: 4 }}>
                    {STATUS_AR[row.status] || row.status}
                  </div>
                </div>
                {row.status === "paid" ? (
                  <span className="badge badge-active">✓ تم</span>
                ) : row.payable ? (
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    disabled={offerBusy === row.id}
                    onClick={() => payOffer(row.id)}
                  >
                    {offerBusy === row.id
                      ? "…"
                      : paymentsEnabled
                        ? row.hosted_invoice_url
                          ? "ادفع الآن"
                          : "تجهيز رابط الدفع"
                        : "قريباً"}
                  </button>
                ) : null}
              </div>
            ))}
          </div>
        </div>
      )}

      <h3 style={{ marginBottom: 16 }}>اختر الباقة</h3>
      <div className="grid grid-3" style={{ maxWidth: 760, marginBottom: 24 }}>
        {plans.map((p) => (
          <div
            key={p.id}
            className="card"
            role="button"
            tabIndex={0}
            style={{
              padding: 18,
              textAlign: "center",
              cursor: "pointer",
              border: plan === p.id ? "2px solid var(--primary)" : undefined,
            }}
            onClick={() => setPlan(p.id)}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") setPlan(p.id);
            }}
          >
            <strong style={{ fontSize: 18 }}>{p.label}</strong>
            <div style={{ fontSize: 22, fontWeight: 800, color: "var(--primary)", marginTop: 6 }}>
              <Price amount={p.price} currency={p.currency} />
            </div>
            <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
              {p.id === "gold"
                ? `أو 3× ${p.installment_amount || 330} ر.س`
                : `لمدة ${p.days} يوماً · دفعة واحدة`}
            </div>
            <ul style={{ textAlign: "start", fontSize: 13, marginTop: 10, paddingInlineStart: 18 }}>
              {(PLAN_FEATURES[p.id] || []).map((f) => (
                <li key={f}>{f}</li>
              ))}
            </ul>
          </div>
        ))}
        {catalog && plans.length === 0 && (
          <div className="banner">تعذّر تحميل الأسعار. حاول مرة أخرى بعد قليل.</div>
        )}
        {!catalog && <div className="spinner">جاري تحميل الباقات…</div>}
      </div>

      {!hideLegacyCheckout && (
        <>
          {plan === "gold" ? (
            <div className="filter-row" style={{ marginBottom: 12 }}>
              <span
                className={`chip ${payMode === "installments" ? "active" : ""}`}
                onClick={() => setPayMode("installments")}
              >
                أقساط 3×330
              </span>
              <span
                className={`chip ${payMode === "full" ? "active" : ""}`}
                onClick={() => setPayMode("full")}
              >
                سداد كامل 990
              </span>
            </div>
          ) : null}

          {payMode === "full" || plan !== "gold" || !showInstallments ? (
            <>
              <p style={{ marginBottom: 12, fontWeight: 600 }}>طريقة الدفع</p>
              <div className="filter-row">
                {METHODS.map((m) => (
                  <span
                    key={m.id}
                    className={`chip ${method === m.id ? "active" : ""}`}
                    onClick={() => setMethod(m.id)}
                  >
                    {m.label}
                  </span>
                ))}
              </div>

              {selected && (
                <div className="card checkout-summary">
                  <div className="checkout-summary__row">
                    <span>الباقة</span>
                    <strong>{selected.label} ({selected.days} يوماً)</strong>
                  </div>
                  <div className="checkout-summary__row">
                    <span>المبلغ المستحق الآن</span>
                    <strong>
                      <Price
                        amount={
                          plan === "gold" && payMode === "installments"
                            ? selected.installment_amount || 330
                            : selected.price
                        }
                        currency={selected.currency}
                      />
                    </strong>
                  </div>
                  <div className="checkout-summary__row">
                    <span>العملة</span>
                    <strong>
                      <CurrencyLabel code={selected.currency} />
                    </strong>
                  </div>
                  <div className="checkout-summary__row">
                    <span>التجديد</span>
                    <strong>لا يتجدد تلقائياً</strong>
                  </div>
                  <div className="checkout-summary__row">
                    <span>يظهر في كشف الحساب باسم</span>
                    <strong dir="ltr">{BUSINESS.statementDescriptor}</strong>
                  </div>
                  <p className="checkout-summary__note">
                    الأسعار شاملة الضرائب المطبقة. الدفع عبر الحساب البنكي / البطاقة فقط.
                    لا استرداد نقدي بعد انتهاء التجربة المجانية، والأقساط المدفوعة غير
                    قابلة للاسترجاع — التفاصيل في{" "}
                    <Link to="/refund-policy">سياسة الاسترداد</Link>.
                  </p>
                </div>
              )}

              <label className="consent-row" style={{ marginTop: 16 }}>
                <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
                <span>
                  قرأت وأوافق على <Link to="/terms" target="_blank" rel="noreferrer">الشروط والأحكام</Link> و
                  <Link to="/refund-policy" target="_blank" rel="noreferrer">سياسة الاسترداد والإلغاء</Link>.
                </span>
              </label>

              <button
                className="btn btn-primary"
                style={{ marginTop: 16 }}
                onClick={checkout}
                disabled={busy || !selected}
              >
                {busy
                  ? "…"
                  : !paymentsEnabled
                    ? "قريباً — جاري تفعيل الدفع"
                    : selected
                      ? plan === "gold" && payMode === "installments"
                        ? `ادفع ${formatPriceText(selected.installment_amount || 330, selected.currency)} للقسط`
                        : plan === "gold" && payMode === "full"
                        ? `ادفع ${formatPriceText(selected.price, selected.currency)} كاملًا`
                        : `ادفع ${formatPriceText(selected.price, selected.currency)} واشترك`
                      : "إتمام الدفع والاشتراك"}
              </button>
            </>
          ) : null}
        </>
      )}

      {msg && <div className="banner" style={{ marginTop: 16 }}>{msg}</div>}
    </div>
  );
}
