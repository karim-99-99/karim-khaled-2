const SENT_KEY = "maram_ads_events_v1";
const PENDING_CHECKOUT_KEY = "maram_pending_checkout_v1";

function storage() {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function readJson(key, fallback) {
  try {
    const raw = storage()?.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw);
  } catch {
    return fallback;
  }
}

function writeJson(key, value) {
  try {
    storage()?.setItem(key, JSON.stringify(value));
  } catch {
    /* ignore quota / private mode */
  }
}

function readSent() {
  const sent = readJson(SENT_KEY, {});
  return sent && typeof sent === "object" ? sent : {};
}

function markSent(key) {
  const sent = readSent();
  sent[key] = Date.now();
  writeJson(SENT_KEY, sent);
}

function alreadySent(key) {
  return Boolean(readSent()[key]);
}

/** GTM reads this queue even if the container script loads later. */
export function ensureDataLayer() {
  if (typeof window === "undefined") return [];
  window.dataLayer = window.dataLayer || [];
  return window.dataLayer;
}

export function pushDataLayer(payload) {
  if (!payload || typeof payload !== "object") return;
  ensureDataLayer().push(payload);
}

function asText(value) {
  return String(value || "").trim();
}

function asMoney(value, fallback = 0) {
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback;
}

/**
 * Fire only after the free week is actually activated.
 * Deduped per student so a refresh or a second click cannot double-count.
 */
export function trackSignUp({ email, phone, userId } = {}) {
  const id = asText(userId) || asText(email) || "anon";
  const key = `sign_up:${id}`;
  if (alreadySent(key)) return false;
  pushDataLayer({
    event: "sign_up",
    user_email: asText(email),
    user_phone: asText(phone),
  });
  markSent(key);
  return true;
}

/** Payment page opened. Media asked for the gold list price in SAR. */
export function trackBeginCheckout({ value = 990, currency = "SAR" } = {}) {
  const last = Number(readJson("maram_begin_checkout_at", 0));
  const now = Date.now();
  // React StrictMode remounts in development; ignore the duplicate within 2s.
  if (Number.isFinite(last) && now - last < 30000) return false;
  writeJson("maram_begin_checkout_at", now);
  pushDataLayer({
    event: "begin_checkout",
    value: asMoney(value, 990),
    currency: asText(currency) || "SAR",
  });
  return true;
}

export function markCheckoutStarted() {
  writeJson(PENDING_CHECKOUT_KEY, { startedAt: Date.now() });
}

function pendingCheckoutStartedAt() {
  const pending = readJson(PENDING_CHECKOUT_KEY, null);
  const startedAt = Number(pending?.startedAt);
  return Number.isFinite(startedAt) ? startedAt : 0;
}

function clearPendingCheckout() {
  try {
    storage()?.removeItem(PENDING_CHECKOUT_KEY);
  } catch {
    /* ignore */
  }
}

export function trackPurchase({
  transaction_id,
  value,
  currency = "SAR",
  plan_name,
  user_email,
  user_phone,
} = {}) {
  const tx = asText(transaction_id);
  if (!tx) return false;
  const key = `purchase:${tx}`;
  if (alreadySent(key)) return false;
  pushDataLayer({
    event: "purchase",
    transaction_id: tx,
    value: asMoney(value, 0),
    currency: asText(currency) || "SAR",
    plan_name: asText(plan_name),
    user_email: asText(user_email),
    user_phone: asText(user_phone),
  });
  markSent(key);
  return true;
}

/**
 * Report newly confirmed paid orders once.
 * Existing payments are remembered on first run so old orders are not resent,
 * unless the student just left for the payment gateway.
 */
export function trackPurchasesFromServer(payments, user) {
  const list = Array.isArray(payments) ? payments : [];
  const bootKey = `purchase_boot:${asText(user?.id) || "anon"}`;
  const pendingAt = pendingCheckoutStartedAt();

  if (!alreadySent(bootKey)) {
    for (const payment of list) {
      const paidAt = payment?.paid_at ? Date.parse(payment.paid_at) : 0;
      const afterPending = Boolean(pendingAt && paidAt && paidAt >= pendingAt - 5000);
      if (!afterPending && payment?.transaction_id) {
        markSent(`purchase:${asText(payment.transaction_id)}`);
      }
    }
    markSent(bootKey);
  }

  let fired = false;
  for (const payment of list) {
    const didFire = trackPurchase({
      transaction_id: payment?.transaction_id,
      value: payment?.value,
      currency: payment?.currency,
      plan_name: payment?.plan_name,
      user_email: user?.email,
      user_phone: user?.phone,
    });
    fired = fired || didFire;
  }

  if (pendingAt && fired) clearPendingCheckout();
  return fired;
}
