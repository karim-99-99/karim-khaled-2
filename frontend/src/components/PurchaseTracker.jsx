import { useEffect } from "react";
import client from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { trackPurchasesFromServer } from "../analytics/dataLayer";

/** After Stripe (or any confirmed payment), report purchase once on return. */
export default function PurchaseTracker() {
  const { user } = useAuth();

  useEffect(() => {
    if (!user || user.role !== "student") return undefined;
    let cancelled = false;

    function sync() {
      client
        .get("/subscription/")
        .then((res) => {
          if (cancelled) return;
          trackPurchasesFromServer(res.data?.successful_payments, user);
        })
        .catch(() => {});
    }

    sync();
    function onVisible() {
      if (document.visibilityState === "visible") sync();
    }
    window.addEventListener("focus", sync);
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      cancelled = true;
      window.removeEventListener("focus", sync);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [user]);

  return null;
}
