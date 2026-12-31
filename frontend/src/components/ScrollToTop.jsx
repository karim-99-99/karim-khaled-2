import { useEffect, useLayoutEffect } from "react";
import { useLocation } from "react-router-dom";

function jumpToTop() {
  if (typeof window === "undefined") return;
  try {
    window.history.scrollRestoration = "manual";
  } catch {
    /* older browsers */
  }
  window.scrollTo(0, 0);
  document.documentElement.scrollTop = 0;
  document.body.scrollTop = 0;
  document.querySelectorAll(".app-shell, main, .container").forEach((el) => {
    if (el instanceof HTMLElement) el.scrollTop = 0;
  });
}

function scrollToHash(hash) {
  const id = decodeURIComponent(String(hash || "").replace(/^#/, ""));
  if (!id) return false;
  const target = document.getElementById(id);
  if (!target) return false;
  target.scrollIntoView({ block: "start" });
  return true;
}

/** Jump to the top on route changes. A hash scrolls to that section and stays. */
export default function ScrollToTop() {
  const { pathname, search, hash } = useLocation();

  useLayoutEffect(() => {
    if (hash && scrollToHash(hash)) return;
    jumpToTop();
  }, [pathname, search, hash]);

  useEffect(() => {
    const go = () => {
      if (hash && scrollToHash(hash)) return;
      jumpToTop();
    };
    go();
    const t1 = window.setTimeout(go, 0);
    const t2 = window.setTimeout(go, 50);
    const t3 = window.setTimeout(go, 200);
    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
      window.clearTimeout(t3);
    };
  }, [pathname, search, hash]);

  return null;
}
