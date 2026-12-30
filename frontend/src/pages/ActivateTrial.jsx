import { useEffect, useRef, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import client from "../api/client";
import { needsTrialActivation } from "../auth/postAuth";
import { useAuth } from "../auth/AuthContext";
import { trackSignUp } from "../analytics/dataLayer";
import bodyHtml from "./handoff/activate-trial.body.html?raw";
import "./handoff/activate-trial.scoped.css";

export default function ActivateTrial() {
  const { user, refreshUser } = useAuth();
  const navigate = useNavigate();
  const rootRef = useRef(null);
  const [busy, setBusy] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [justActivated, setJustActivated] = useState(false);
  const [err, setErr] = useState("");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    setReady(true);
  }, [user]);

  useEffect(() => {
    if (!ready) return undefined;
    if (!user) {
      const root = rootRef.current;
      if (!root) return undefined;
      const onGuest = (e) => {
        const a = e.target.closest("a,button");
        if (!a || !root.contains(a)) return;
        const label = (a.textContent || "").replace(/\s+/g, " ").trim();
        if (label.includes("فعّل الأسبوع المجاني") || label.includes("ابدأ الأسبوع المجاني")) {
          e.preventDefault();
          navigate("/register?next=/activate");
        }
      };
      root.querySelectorAll("a,button").forEach((el) => {
        if ((el.textContent || "").includes("فعّل الأسبوع المجاني")) {
          el.textContent = "ابدأ الأسبوع المجاني";
        }
      });
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      while (walker.nextNode()) {
        const node = walker.currentNode;
        const t = node.nodeValue || "";
        if (t.includes("احضر الحصص المباشرة")) {
          node.nodeValue = "أسبوعك المجاني: أول درس من كل مادة مفتوح لك 7 أيام، بدون دفع";
        }
      }
      root.addEventListener("click", onGuest);
      return () => root.removeEventListener("click", onGuest);
    }
    if (!needsTrialActivation(user) && !justActivated && !(user.billing?.trial_active || user.billing?.trial_ended)) {
      return undefined;
    }

    const root = rootRef.current;
    if (!root) return undefined;
    if (user.billing?.trial_active || user.billing?.trial_ended) {
      root.querySelectorAll("a,button").forEach((el) => {
        if ((el.textContent || "").includes("فعّل الأسبوع المجاني")) {
          el.textContent = "اختر طريقة الدفع";
        }
      });
    }

    const initial = (user.full_name || "م").trim().charAt(0) || "م";
    root.querySelectorAll("header span").forEach((el) => {
      const t = (el.textContent || "").trim();
      if (t.length === 1 && /[أ-يA-Za-z]/.test(t)) el.textContent = initial;
    });

    async function activate(e) {
      e.preventDefault();
      if (busy) return;
      setBusy(true);
      setErr("");
      try {
        const alreadyOnTrial = Boolean(user?.billing?.trial_active);
        await client.post("/subscription/trial/request/");
        const refreshed = await refreshUser();
        if (!alreadyOnTrial) {
          trackSignUp({
            email: refreshed?.email || user?.email,
            phone: refreshed?.phone || user?.phone,
            userId: refreshed?.id || user?.id,
          });
        }
        setJustActivated(true);
        setModalOpen(true);
      } catch (ex) {
        setErr(ex.response?.data?.detail || "تعذّر تفعيل الأسبوع المجاني");
      } finally {
        setBusy(false);
      }
    }

    function onClick(e) {
      const a = e.target.closest("a,button");
      if (!a || !root.contains(a)) return;
      const label = (a.textContent || "").replace(/\s+/g, " ").trim();
      const href = (a.getAttribute?.("href") || "").trim();

      if (label.includes("تواصل")) {
        e.preventDefault();
        window.location.href = "https://t.me/MARAMEDU0";
        return;
      }
      if (label.includes("فعّل الأسبوع المجاني") || label.includes("اختر طريقة الدفع")) {
        e.preventDefault();
        if (label.includes("اختر طريقة الدفع") || user?.billing?.trial_active || user?.billing?.trial_ended) {
          navigate("/subscription");
          return;
        }
        activate(e);
        return;
      }
      if (label === "حسناً") {
        e.preventDefault();
        setModalOpen(false);
        navigate("/");
        return;
      }
      if (label.includes("اشترك الآن")) {
        e.preventDefault();
        navigate("/subscription");
        return;
      }
      if (label === "حسابي") {
        e.preventDefault();
        navigate("/profile");
        return;
      }
      if (label === "الرئيسية") {
        e.preventDefault();
        navigate(justActivated || user?.billing?.trial_active ? "/" : "/activate");
        return;
      }
      if (label === "الدورات") {
        e.preventDefault();
        navigate(justActivated || user?.has_active_subscription ? "/courses" : "/activate");
        return;
      }
      if (label === "اشتراكي") {
        e.preventDefault();
        navigate("/subscription");
        return;
      }
      if (href === "#" && !label.includes("قريباً") && !label.includes("تواصل")) {
        e.preventDefault();
      }
    }

    root.addEventListener("click", onClick);
    return () => root.removeEventListener("click", onClick);
  }, [busy, justActivated, navigate, ready, refreshUser, user]);

  const paid = Boolean(user?.billing?.installment_1_paid || (user?.has_active_subscription && !user?.billing?.trial_active && user?.billing?.trial_started_at && user?.billing?.installment_1_paid));
  if (user && paid) return <Navigate to="/subscription" replace />;
  if (user?.role === "student" && user.profile_complete === false) {
    return <Navigate to="/complete-profile" replace />;
  }
  if (
    user &&
    ready &&
    !needsTrialActivation(user) &&
    !justActivated &&
    !modalOpen &&
    (user.billing?.trial_active || user.billing?.trial_ended)
  ) {
    // Stay so the button can say choose a payment method.
  } else if (user && ready && !needsTrialActivation(user) && !justActivated && !modalOpen) {
    return <Navigate to="/" replace />;
  }

  return (
    <div
      className={`handoff-activate${modalOpen ? " modal-open" : ""}`}
      ref={rootRef}
    >
      <div dangerouslySetInnerHTML={{ __html: bodyHtml }} />
      {err ? (
        <p className="error-text" style={{ textAlign: "center", padding: 12 }}>
          {err}
        </p>
      ) : null}
      {busy ? (
        <div
          aria-live="polite"
          style={{
            position: "fixed",
            insetInlineStart: 16,
            bottom: 16,
            background: "#0d467d",
            color: "#fff",
            padding: "8px 14px",
            borderRadius: 12,
            fontWeight: 700,
            zIndex: 90,
          }}
        >
          جاري التفعيل…
        </div>
      ) : null}
    </div>
  );
}
