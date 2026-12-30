import { useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import client from "../api/client";
import bodyHtml from "../pages/handoff/landing-offer.body.html?raw";
import "../pages/handoff/landing-offer.scoped.css";

function applySeats(root, seatsLeft) {
  if (!root || seatsLeft == null || Number.isNaN(Number(seatsLeft))) return;
  const n = String(Math.max(0, Math.min(10, Number(seatsLeft))));
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  for (const node of nodes) {
    const t = node.nodeValue || "";
    if (!/تبقى/.test(t) && !/\bمن 10\b/.test(t) && !/مقاعد/.test(t)) continue;
    // Replace standalone marketing seat counts that ship as 7 in the mockup.
    node.nodeValue = t
      .replace(/تبقى\s*7\s*من\s*10/g, `تبقى ${n} من 10`)
      .replace(/تبقى\s*7(\s*مقاعد)/g, `تبقى ${n}$1`)
      .replace(/(تبقى\s*)7(\s*\n|\s*$)/g, `$1${n}$2`);
  }
  root.querySelectorAll("[data-seats-left]").forEach((el) => {
    el.textContent = n;
  });
}

const FREE_WEEK = "أسبوعك المجاني: أول درس من كل مادة مفتوح لك 7 أيام، بدون دفع";

function applyPlanCopy(root, plan) {
  if (!root) return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  for (const node of nodes) {
    let t = node.nodeValue || "";
    if (t.includes("جرّب كأنك مشترك")) node.nodeValue = FREE_WEEK;
    if (t.includes("تحضر الحصص المباشرة")) {
      node.nodeValue = "أول درس من كل مادة، وتجميعات الدرس الأول، وواجب الدرس الأول";
    }
    if (plan?.installment_count) {
      t = node.nodeValue || "";
      node.nodeValue = t
        .replace(/3 دفعات/g, `${plan.installment_count} دفعات`)
        .replace(/990/g, String(plan.full_price || plan.price || "990"))
        .replace(/330/g, String(plan.installment_amount || "330"));
    }
  }
}

export default function HandoffLanding({ ctaTo = "/activate" }) {
  const rootRef = useRef(null);
  const navigate = useNavigate();

  useEffect(() => {
    const root = rootRef.current;
    if (!root) return undefined;
    const ensureChrome = () => {
      root.querySelectorAll("a").forEach((link) => {
        const label = (link.textContent || "").replace(/\s+/g, " ").trim();
        if (label !== "احجز مقعدك" || link.dataset.loginAdded === "1") return;
        link.dataset.loginAdded = "1";
        const login = document.createElement("a");
        login.href = "/login";
        login.textContent = "تسجيل الدخول";
        login.style.cssText =
          "display:inline-flex;align-items:center;min-height:44px;margin-inline-start:10px;font-weight:800;color:#0c2f55;";
        link.insertAdjacentElement("afterend", login);
        const parent = link.parentElement;
        if (parent) parent.style.gap = "8px";
      });

      if (!root.querySelector("[data-landing-footer]")) {
        const footer = document.createElement("footer");
        footer.dataset.landingFooter = "1";
        footer.style.cssText =
          "max-width:1240px;margin:0 auto;padding:18px 16px 28px;display:flex;flex-wrap:wrap;gap:12px 16px;justify-content:center;font-size:13px;";
        [
          ["الأسعار", "/pricing"],
          ["الشروط", "/terms"],
          ["الخصوصية", "/privacy"],
          ["الاسترداد", "/refund-policy"],
          ["اتصل بنا", "/contact"],
        ].forEach(([label, href]) => {
          const a = document.createElement("a");
          a.href = href;
          a.textContent = label;
          footer.appendChild(a);
        });
        root.appendChild(footer);
      }
    };

    let cancelled = false;
    let goldPlan = null;
    const refreshCopy = () => applyPlanCopy(root, goldPlan);
    client
      .get("/subscription/plans/")
      .then((res) => {
        goldPlan = (res.data?.plans || []).find((p) => p.id === "gold") || null;
        if (!cancelled) refreshCopy();
      })
      .catch(() => refreshCopy());

    client
      .get("/public/landing-stats/")
      .then((res) => {
        if (cancelled) return;
        applySeats(root, res.data?.seats_left);
      })
      .catch(() => {});

    function onClick(e) {
      const a = e.target.closest("a");
      if (!a || !root.contains(a)) return;
      const href = (a.getAttribute("href") || "").trim();
      const label = (a.textContent || "").replace(/\s+/g, " ").trim();

      if (href.startsWith("http") || href.startsWith("mailto:")) return;
      if (href.startsWith("/") && !href.startsWith("/#")) {
        e.preventDefault();
        navigate(href);
        return;
      }

      // Booking CTAs → create account / continue subscription
      if (
        label.includes("احجز مقعدك") ||
        label.includes("سجّل الحين") ||
        label.includes("احجز مقعدك الآن") ||
        label.includes("جرّب الأسبوع")
      ) {
        e.preventDefault();
        navigate(ctaTo);
        return;
      }

      if (href === "#" || href === "") {
        e.preventDefault();
      }
    }

    ensureChrome();
    const observer = new MutationObserver(() => {
      ensureChrome();
      refreshCopy();
    });
    observer.observe(root, { childList: true, subtree: true });

    root.addEventListener("click", onClick);
    return () => {
      cancelled = true;
      observer.disconnect();
      root.removeEventListener("click", onClick);
    };
  }, [ctaTo, navigate]);

  return (
    <div
      className="handoff-landing"
      ref={rootRef}
      // Full handoff HTML 02 (mobile / tablet / laptop variants)
      dangerouslySetInnerHTML={{ __html: bodyHtml }}
    />
  );
}
