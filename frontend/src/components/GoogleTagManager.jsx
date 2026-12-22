import { useEffect, useState } from "react";
import client from "../api/client";
import { ensureDataLayer } from "../analytics/dataLayer";

const DEFAULT_GTM = "GTM-PW3P48M8";
const ENV_GTM = (import.meta.env.VITE_GTM_ID || DEFAULT_GTM).trim().toUpperCase();

function normalizeGtmId(raw) {
  const value = String(raw || "")
    .trim()
    .toUpperCase();
  if (!value) return "";
  const id = value.startsWith("GTM-") ? value : `GTM-${value}`;
  return /^GTM-[A-Z0-9]+$/.test(id) ? id : "";
}

function injectGtm(containerId) {
  if (typeof document === "undefined" || !containerId) return;
  const existing = document.getElementById("maram-gtm-script");
  if (existing?.src?.includes(containerId)) return;
  if (existing) existing.remove();

  ensureDataLayer().push({ "gtm.start": Date.now(), event: "gtm.js" });

  const script = document.createElement("script");
  script.id = "maram-gtm-script";
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtm.js?id=${encodeURIComponent(containerId)}`;
  const firstScript = document.getElementsByTagName("script")[0];
  if (firstScript?.parentNode) {
    firstScript.parentNode.insertBefore(script, firstScript);
  } else {
    document.head.appendChild(script);
  }

  const existingNoscript = document.getElementById("maram-gtm-noscript");
  if (existingNoscript) existingNoscript.remove();
  const noscript = document.createElement("noscript");
  noscript.id = "maram-gtm-noscript";
  const iframe = document.createElement("iframe");
  iframe.src = `https://www.googletagmanager.com/ns.html?id=${encodeURIComponent(containerId)}`;
  iframe.height = "0";
  iframe.width = "0";
  iframe.style.display = "none";
  iframe.style.visibility = "hidden";
  iframe.title = "Google Tag Manager";
  noscript.appendChild(iframe);
  document.body.insertBefore(noscript, document.body.firstChild);
}

/**
 * Loads Google Tag Manager site-wide so media can install pixels (Meta, TikTok, …)
 * inside the GTM container without redeploying the app.
 *
 * Priority: admin MarketingConfig.gtm_container_id → VITE_GTM_ID env → GTM-PW3P48M8.
 */
export default function GoogleTagManager() {
  const [containerId, setContainerId] = useState(() => normalizeGtmId(ENV_GTM));

  useEffect(() => {
    let cancelled = false;
    client
      .get("/public/site-tracking/")
      .then((res) => {
        if (cancelled) return;
        const fromApi = normalizeGtmId(res.data?.gtm_container_id);
        if (fromApi) setContainerId(fromApi);
      })
      .catch(() => {
        /* keep env / default container */
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (containerId) injectGtm(containerId);
  }, [containerId]);

  return null;
}
