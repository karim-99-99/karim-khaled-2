import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import client from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { BUSINESS } from "../legal/business";
import Price, { CurrencyLabel } from "../components/Price";
import { PLAN_FEATURES, fetchPlans, formatPriceText } from "../utils/plans";
import { formatDay, formatDayTime, formatMoney } from "../utils/displayFormat";
import {
  markCheckoutStarted,
  trackBeginCheckout,
  trackPurchase,
  trackSignUp,
} from "../analytics/dataLayer";

const PAYMENTS_COMING_SOON = "جاري تفعيل هذه الخاصية قريباً";

function formatTrialEnd(iso) {
  if (!iso) return "";
  try {
    return formatDayTime(iso);
  } catch {
    return iso;
  }
}

/** Card and Apple Pay. Apple Pay is completed on the Stripe invoice page. */
const METHODS = [
  { id: "card", label: "حساب بنكي / بطاقة (مدى · فيزا · ماستركارد)" },
  { id: "apple_pay", label: "Apple Pay" },
];
const PLAN_AR = { gold: "الذهبية", silver: "الفضية", monthly: "شهرية", quarterly: "فصلية", yearly: "سنوية" };

const STATUS_AR = {
  scheduled: "مجدول",
  open: "بانتظار الدفع",
  paid: "مدفوع",
  void: "ملغى",
  draft: "مسودة",
};

export default function Subscription() {
  const { user, refreshUser } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [payReturn, setPayReturn] = useState("");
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

  function load() {
    client.get("/subscription/").then((res) => setState(res.data));
  }
  useEffect(() => {
    load();
    fetchPlans()
      .then(setCatalog)
      .catch(() => setCatalog({ plans: [], currency: "" }));
  }, []);

  useEffect(() => {
    const payment = searchParams.get("payment");
    const sessionId = searchParams.get("session_id");
    if (payment === "cancel") {
      setPayReturn("لم يكتمل الدفع");
      return undefined;
    }
    if (payment !== "success" || !sessionId) return undefined;
    setPayReturn("نتأكد من الدفع");
    let stop = false;
    const tick = () => {
      client
        .get("/subscription/payment-status/", { params: { session_id: sessionId } })
        .then((res) => {
          if (stop) return;
          if (res.data?.paid) {
            setPayReturn(
              `تم الدفع وتفعيل اشتراكك · ${res.data.amount || ""} · ${res.data.access_message || ""}`,
            );
            load();
            refreshUser();
            return;
          }
          window.setTimeout(tick, 2000);
        })
        .catch(() => {
          if (!stop) window.setTimeout(tick, 2000);
        });
    };
    tick();
    return () => {
      stop = true;
    };
  }, [searchParams]);

  const plans = catalog?.plans || [];
  const selected = plans.find((p) => p.id === plan) || null;
  const billing = state?.billing;
  const installments = billing?.installments || [];
  const offers = billing?.offers || [];
  const showInstallments = billing?.exists && installments.length > 0;
  const hideLegacyCheckout = showInstallments && payMode !== "full";
  const canRequestTrial = Boolean(billing?.can_request_trial) && !billing?.trial_active;
  const trialActive = Boolean(billing?.trial_active);
  // Paid Gold access starts at installment 1, even while the free-week dates are still open.
  const showFreeWeek = Boolean(
    billing?.first_lesson_only || (trialActive && !billing?.installment_1_paid),
  );
  const paymentsReady = state != null || catalog != null;
  const paymentsEnabled =
    state?.payments_enabled ?? catalog?.payments_enabled ?? false;
  const paymentsMessage =
    state?.payments_message || catalog?.payments_message || PAYMENTS_COMING_SOON;

  async function requestFreeTrial() {
    setTrialBusy(true);
    setMsg("");
    try {
      const alreadyOnTrial = Boolean(user?.billing?.trial_active);
      const { data } = await client.post("/subscription/trial/request/");
      if (!alreadyOnTrial) {
        trackSignUp({
          email: user?.email,
          phone: user?.phone,
          userId: user?.id,
        });
      }
      if (data.billing) {
        setState((s) => ({
          ...(s || {}),
          billing: data.billing,
          active: true,
          subscription: data.subscription || s?.subscription,
        }));
      }
      setMsg("تم تفعيل الأسبوع المجاني");
      await refreshUser();
      load();
      navigate("/");
    } catch (e) {
      setMsg(e.response?.data?.detail || "تعذّر تفعيل الأسبوع المجاني");
    } finally {
      setTrialBusy(false);
    }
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
      const body = { plan, method };
      if (plan === "gold" && payMode === "full") {
        body.pay_mode = "full";
      }
      const quote = billing?.quote?.options;
      const amount =
        plan === "gold" && payMode === "full"
          ? quote?.full?.amount
          : quote?.installment?.amount;
      trackBeginCheckout({ value: Number(amount || 0), currency: "SAR" });
      const { data } = await client.post("/subscription/checkout/", body);
      if (data.pay_url) {
        markCheckoutStarted();
        window.location.href = data.pay_url;
        return;
      }
      if (data.purchase) {
        trackPurchase({
          ...data.purchase,
          user_email: user?.email,
          user_phone: user?.phone,
        });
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
      trackBeginCheckout({
        value: Number(billing?.quote?.options?.installment?.amount || 0),
        currency: "SAR",
      });
      const { data } = await client.post("/subscription/checkout/", {
        plan: "gold",
        method: "card",
        pay_mode: "installment",
      });
      if (data.pay_url) {
        markCheckoutStarted();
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
        markCheckoutStarted();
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
      {payReturn ? <div className="banner" style={{ marginBottom: 16 }}>{payReturn}</div> : null}

      {showFreeWeek ? (
        <div className="card" style={{ padding: 24, marginBottom: 24, border: "2px solid var(--success)" }}>
          <h2 style={{ fontSize: 20, marginBottom: 8 }}>تم تفعيل الأسبوع المجاني</h2>
          <p style={{ color: "var(--text-muted)", marginBottom: 4 }}>أنت في فترة الأسبوع المجاني</p>
          <p style={{ fontWeight: 700, color: "var(--primary)" }}>
            {billing.access_message || `ينتهي في: ${formatTrialEnd(billing.trial_ends_at)}`}
          </p>
          <p style={{ color: "var(--text-muted)", marginTop: 12, fontSize: 14 }}>
            خلال هذه الفترة يتاح لك أول درس من كل مادة. بعد انتهائها يمكنك إكمال الاشتراك المدفوع.
          </p>
        </div>
      ) : null}

      {state?.active && !showFreeWeek ? (
        <div className="card" style={{ padding: 24, marginBottom: 24, border: "2px solid var(--success)" }}>
          <h2 style={{ fontSize: 20, marginBottom: 8 }}>الاشتراك نشط</h2>
          <p style={{ color: "var(--text-muted)" }}>الباقة: {PLAN_AR[state.subscription.plan] || state.subscription.plan}</p>
          <p style={{ fontWeight: 700, color: "var(--primary)", marginTop: 8 }}>
            {billing?.access_message}
          </p>
          {billing?.content_unlock_frozen ? (
            <p className="banner" style={{ marginTop: 12 }}>
              تم إيقاف فتح الدروس الجديدة بسبب تأخر قسط. المحتوى السابق يبقى متاحاً.
            </p>
          ) : null}
          <p style={{ color: "var(--text-muted)", marginTop: 8, fontSize: 14 }}>
            الاشتراك لا يتجدد تلقائياً. أي باقة جديدة تُضاف بعد تاريخ الانتهاء الحالي.
          </p>
        </div>
      ) : null}

      {!paymentsReady ? <div className="spinner">جاري التحميل…</div> : null}

      {paymentsReady && !paymentsEnabled && (
        <div className="banner" style={{ marginBottom: 24 }}>
          {paymentsMessage}
        </div>
      )}

      {billing?.diamond_offer ? (
        <div className="card" style={{ padding: 24, marginBottom: 24 }}>
          <h2 style={{ fontSize: 20, marginBottom: 8 }}>خطة مخصصة لك</h2>
          <p>المواد: {(billing.diamond_offer.subject_labels || []).join("، ")}</p>
          <p>السعر: {billing.diamond_offer.price} ريال</p>
          <p>دفعة واحدة: {billing.diamond_offer.full_price} ريال</p>
          <p>القسط الأول: {billing.diamond_offer.first_installment} ريال</p>
          <p style={{ color: "var(--text-muted)", fontSize: 14 }}>
            الخطة الذهبية ليست فردية، بل في مجموعة من 10 طلاب أو أقل
          </p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={async () => {
              if (!paymentsEnabled) {
                setMsg(paymentsMessage);
                return;
              }
              try {
                const { data } = await client.post("/subscription/checkout/", {
                  plan: "diamond",
                  diamond_offer_id: billing.diamond_offer.id,
                  pay_mode: "installment",
                  method: "card",
                });
                if (data.pay_url) window.location.href = data.pay_url;
                else setMsg(data.detail || paymentsMessage);
              } catch (e) {
                setMsg(e.response?.data?.detail || paymentsMessage);
              }
            }}
          >
            ادفع القسط {billing.diamond_offer.first_installment} ريال
          </button>{" "}
          <button
            type="button"
            className="btn btn-secondary"
            onClick={async () => {
              if (!window.confirm("إلغاء الخطة المخصصة والعودة للخطة الذهبية؟")) return;
              try {
                await client.post("/subscription/diamond/cancel/");
                load();
              } catch (e) {
                setMsg(e.response?.data?.detail || "تعذّر الإلغاء");
              }
            }}
          >
            إلغاء والعودة للخطة الذهبية
          </button>
        </div>
      ) : null}

      {billing?.quote?.season_closed ? (
        <div className="banner" style={{ marginBottom: 24 }}>انتهى موسم التحصيلي</div>
      ) : null}

      {showInstallments && (
        <div className="card" style={{ padding: 24, marginBottom: 24 }}>
          <h2 style={{ fontSize: 20, marginBottom: 8 }}>
            {state?.subscription?.plan === "diamond" ? "أقساط الخطة المخصصة" : "أقساط الباقة الذهبية"}
          </h2>
          <p style={{ color: "var(--text-muted)", marginBottom: 16, fontSize: 14 }}>
            {billing?.billing_mode === "manual"
              ? "أقساط بمواعيد مخصصة من الإدارة"
              : `${installments.length} دفعات · ${installments.map((row) => formatMoney(row.amount)).join(" ثم ")}`}
          </p>
          <p style={{ color: "var(--text-muted)", marginBottom: 16, fontSize: 14 }}>
            الدفع من صفحة الفاتورة بالبطاقة أو Apple Pay. زر Apple Pay يظهر على الآيفون أو الماك إذا كان مفعّلاً على الجهاز.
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
                    {formatMoney(row.amount)} · استحقاق {formatDay(row.due_date)}
                    {row.overdue && row.status !== "paid" ? " · متأخر" : ""}
                  </div>
                  <div style={{ fontSize: 13, marginTop: 4 }}>
                    {STATUS_AR[row.status] || row.status}
                  </div>
                </div>
                {row.status === "paid" ? (
                  <span className="badge badge-active">✓ تم</span>
                ) : billing?.quote?.options?.installment?.available === false ? (
                  <span className="badge">الدفع بالتقسيط غير متاح</span>
                ) : (billing?.quote?.options?.installment?.numbers || []).includes(row.number) &&
                  (billing?.quote?.options?.installment?.numbers || []).length > 1 ? (
                  <span className="badge">ضمن دفعة {formatMoney(billing.quote.options.installment.amount)}</span>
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
          {billing?.quote?.options?.installment?.available &&
          (billing?.quote?.options?.installment?.numbers || []).length > 1 ? (
            <button
              type="button"
              className="btn btn-primary"
              style={{ marginTop: 16 }}
              onClick={() => payInstallment(billing.quote.options.installment.numbers[0])}
            >
              ادفع القسطين معًا {formatMoney(billing.quote.options.installment.amount)}
            </button>
          ) : null}
          <div style={{ marginTop: 16 }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={async () => {
                if (!paymentsEnabled) {
                  setMsg(paymentsMessage);
                  return;
                }
                if (billing?.quote?.options?.remaining?.available) {
                  trackBeginCheckout({
                    value: Number(billing.quote.options.remaining.amount),
                    currency: "SAR",
                  });
                  try {
                    const { data } = await client.post("/subscription/checkout/", {
                      plan: "gold",
                      method: "card",
                      pay_mode: "remaining",
                    });
                    if (data.pay_url) window.location.href = data.pay_url;
                    else setMsg(data.detail || paymentsMessage);
                  } catch (e) {
                    setMsg(e.response?.data?.detail || paymentsMessage);
                  }
                  return;
                }
                setPayMode(payMode === "full" ? "installments" : "full");
              }}
            >
              {billing?.quote?.options?.remaining?.available
                ? `القسطان معًا ${billing.quote.options.remaining.amount} ريال`
                : billing?.quote?.options?.full?.available
                  ? `أو ادفع كامل ${billing.quote.options.full.amount} ريال دفعة واحدة`
                  : ""}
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
                    {formatMoney(row.amount)}
                    {row.due_date ? ` · استحقاق ${formatDay(row.due_date)}` : ""}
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
        {plans.filter((p) => p.id !== "silver").map((p) => (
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
                ? `أو 3× ${formatMoney(p.installment_amount || 330)}`
                : `دفعة واحدة · حتى ${p.season_end || ""}`}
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
              {method === "apple_pay" ? (
                <p style={{ color: "var(--text-muted)", marginBottom: 12, fontSize: 14 }}>
                  بعد الضغط على ادفع، تفتح صفحة Stripe. زر Apple Pay يظهر هناك على الآيفون أو الماك إذا كان Apple Pay مفعّلاً على الجهاز.
                </p>
              ) : null}

              {selected && (
                <div className="card checkout-summary">
                  <div className="checkout-summary__row">
                    <span>الباقة</span>
                    <strong>{selected.label}</strong>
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
                    الأسعار شاملة الضرائب المطبقة. الدفع بالبطاقة أو Apple Pay.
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
