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
  // Nested shells that sometimes become the scrollport on mobile.
  document.querySelectorAll(".app-shell, main, .container").forEach((el) => {
    if (el instanceof HTMLElement) el.scrollTop = 0;
  });
}

/** Jump to the top of the window on every route change. */
export default function ScrollToTop() {
  const { pathname, search, hash } = useLocation();

  useLayoutEffect(() => {
    jumpToTop();
  }, [pathname, search, hash]);

  useEffect(() => {
    jumpToTop();
    // Lazy pages paint after the first paint — re-assert top shortly after.
    const t1 = window.setTimeout(jumpToTop, 0);
    const t2 = window.setTimeout(jumpToTop, 50);
    const t3 = window.setTimeout(jumpToTop, 200);
    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
      window.clearTimeout(t3);
    };
  }, [pathname, search, hash]);

  return null;
}
