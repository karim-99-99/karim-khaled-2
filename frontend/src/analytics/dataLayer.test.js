import assert from "node:assert/strict";
import test from "node:test";
import {
  markCheckoutStarted,
  trackBeginCheckout,
  trackPurchase,
  trackPurchasesFromServer,
  trackSignUp,
} from "./dataLayer.js";

function installBrowserStubs() {
  const store = new Map();
  globalThis.window = globalThis;
  globalThis.localStorage = {
    getItem(key) {
      return store.has(key) ? store.get(key) : null;
    },
    setItem(key, value) {
      store.set(key, String(value));
    },
    removeItem(key) {
      store.delete(key);
    },
  };
  globalThis.window.dataLayer = [];
  return store;
}

test("sign_up fires once with email and phone", () => {
  installBrowserStubs();
  assert.equal(
    trackSignUp({ email: "a@test.local", phone: "+966500000000", userId: 9 }),
    true,
  );
  assert.equal(
    trackSignUp({ email: "a@test.local", phone: "+966500000000", userId: 9 }),
    false,
  );
  assert.deepEqual(window.dataLayer, [
    {
      event: "sign_up",
      user_email: "a@test.local",
      user_phone: "+966500000000",
    },
  ]);
});

test("begin_checkout uses SAR gold price", () => {
  installBrowserStubs();
  trackBeginCheckout();
  trackBeginCheckout();
  assert.deepEqual(window.dataLayer, [
    { event: "begin_checkout", value: 990, currency: "SAR" },
  ]);
});

test("purchase fires once per transaction id", () => {
  installBrowserStubs();
  const payload = {
    transaction_id: "42",
    value: 330,
    currency: "SAR",
    plan_name: "الباقة الذهبية",
    user_email: "a@test.local",
    user_phone: "+966500000000",
  };
  assert.equal(trackPurchase(payload), true);
  assert.equal(trackPurchase(payload), false);
  assert.equal(window.dataLayer.length, 1);
  assert.equal(window.dataLayer[0].event, "purchase");
  assert.equal(window.dataLayer[0].transaction_id, "42");
  assert.equal(window.dataLayer[0].value, 330);
});

test("existing payments are not resent on first load", () => {
  installBrowserStubs();
  trackPurchasesFromServer(
    [
      {
        transaction_id: "7",
        value: 990,
        currency: "SAR",
        plan_name: "الباقة الذهبية",
        paid_at: "2026-01-01T00:00:00Z",
      },
    ],
    { id: 3, email: "a@test.local", phone: "+9665" },
  );
  assert.equal(window.dataLayer.length, 0);
});

test("payment after checkout redirect is reported", () => {
  installBrowserStubs();
  markCheckoutStarted();
  trackPurchasesFromServer(
    [
      {
        transaction_id: "88",
        value: 330,
        currency: "SAR",
        plan_name: "الباقة الذهبية",
        paid_at: new Date().toISOString(),
      },
    ],
    { id: 3, email: "a@test.local", phone: "+9665" },
  );
  assert.equal(window.dataLayer.length, 1);
  assert.equal(window.dataLayer[0].event, "purchase");
  assert.equal(window.dataLayer[0].transaction_id, "88");
  assert.equal(window.dataLayer[0].user_email, "a@test.local");
});
