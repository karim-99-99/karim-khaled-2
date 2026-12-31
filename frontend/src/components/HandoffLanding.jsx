import { useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import client from "../api/client";
import bodyHtml from "../pages/handoff/landing-offer.body.html?raw";
import "../pages/handoff/landing-offer.scoped.css";

function seatNodes(root) {
  return [...root.querySelectorAll("span.sc-interp")].filter((el) =>
    (el.parentElement?.textContent || "").includes("تبقى"),
  );
}

function applySeats(root, seatsLeft) {
  if (!root) return;
  const nodes = seatNodes(root);
  if (seatsLeft == null || Number.isNaN(Number(seatsLeft))) {
    nodes.forEach((el) => {
      const box = el.parentElement;
      if (box) box.style.display = "none";
    });
    return;
  }
  const n = String(Math.max(0, Math.min(10, Number(seatsLeft))));
  nodes.forEach((el) => {
    el.dataset.seatsLeft = "1";
    if (el.firstChild && el.firstChild.nodeType === Node.TEXT_NODE) {
      if (el.firstChild.nodeValue !== n) el.firstChild.nodeValue = n;
    } else if (el.textContent !== n) {
      el.textContent = n;
    }
    if (el.parentElement) el.parentElement.style.display = "";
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
      const amounts = (plan.installments || [])
        .map((row) => String(row.amount || "").replace(/\.00$/, ""))
        .filter(Boolean);
      let next = t
        .replace(/3 دفعات/g, `${plan.installment_count} دفعات`)
        .replace(/990/g, String(plan.full_price || plan.price || "990"))
        .replace(/330/g, String(plan.installment_amount || "330"));
      if (amounts.length && next.includes("دفعات") && !next.includes(amounts[0])) {
        next = `${next.trim()} · ${amounts.join(" + ")}`;
      }
      node.nodeValue = next;
    }
  }
}

export default function HandoffLanding({ ctaTo = "/activate" }) {
  const rootRef = useRef(null);
  const navigate = useNavigate();

  useEffect(() => {
    const root = rootRef.current;
    if (!root) return undefined;
    root.querySelectorAll('a[aria-label="الدعم الفني على تيليجرام"] span:last-child').forEach((el) => {
      el.classList.add("support-label");
    });
    root.querySelectorAll("div").forEach((el) => {
      if ((el.textContent || "").trim() === "+8000" && el.parentElement?.parentElement) {
        el.parentElement.parentElement.style.left = "8px";
      }
    });
    const fixMobileBits = () => {
      root.querySelectorAll('a[aria-label="الدعم الفني على تيليجرام"] span:last-child').forEach((el) => {
        el.classList.add("support-label");
      });
      root.querySelectorAll("div").forEach((el) => {
        if ((el.textContent || "").trim() === "+8000" && el.parentElement?.parentElement) {
          el.parentElement.parentElement.style.left = "16px";
        }
      });
    };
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
    let seatsLeft = undefined;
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
        seatsLeft = res.data?.seats_left;
        applySeats(root, seatsLeft);
      })
      .catch(() => {
        seatsLeft = null;
        if (!cancelled) applySeats(root, null);
      });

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
      if (seatsLeft !== undefined) applySeats(root, seatsLeft);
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
