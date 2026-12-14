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

export default function HandoffLanding({ ctaTo = "/register" }) {
  const rootRef = useRef(null);
  const navigate = useNavigate();

  useEffect(() => {
    const root = rootRef.current;
    if (!root) return undefined;

    let cancelled = false;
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

      // Booking CTAs → create account / continue subscription
      if (
        label.includes("احجز مقعدك") ||
        label.includes("سجّل الحين") ||
        label.includes("احجز مقعدك الآن")
      ) {
        e.preventDefault();
        navigate(ctaTo);
        return;
      }

      if (href === "#" || href === "") {
        e.preventDefault();
      }
    }

    root.addEventListener("click", onClick);
    return () => {
      cancelled = true;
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
