import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import {
  OG_IMAGE,
  OG_IMAGE_ALT,
  SITE_NAME,
  THEME_COLOR,
  jsonLdFor,
  resolveSeo,
} from "./site";

function setMeta(attr, key, content) {
  let el = document.head.querySelector(`meta[${attr}="${key}"]`);
  if (!el) {
    el = document.createElement("meta");
    el.setAttribute(attr, key);
    document.head.appendChild(el);
  }
  el.setAttribute("content", content);
}

function setLink(rel, href, hreflang) {
  const el = document.createElement("link");
  el.rel = rel;
  el.href = href;
  if (hreflang) el.hreflang = hreflang;
  document.head.appendChild(el);
}

export default function Seo() {
  const { pathname } = useLocation();

  useEffect(() => {
    const seo = resolveSeo(pathname);
    document.title = seo.title;
    document.documentElement.lang = "ar";

    setMeta("name", "description", seo.description);
    setMeta("name", "robots", seo.robots);
    setMeta("name", "theme-color", THEME_COLOR);
    setMeta("name", "application-name", SITE_NAME);
    setMeta("property", "og:type", "website");
    setMeta("property", "og:site_name", SITE_NAME);
    setMeta("property", "og:locale", "ar_SA");
    setMeta("property", "og:title", seo.title);
    setMeta("property", "og:description", seo.description);
    setMeta("property", "og:url", seo.url);
    setMeta("property", "og:image", OG_IMAGE);
    setMeta("property", "og:image:alt", OG_IMAGE_ALT);
    setMeta("name", "twitter:card", "summary_large_image");
    setMeta("name", "twitter:title", seo.title);
    setMeta("name", "twitter:description", seo.description);
    setMeta("name", "twitter:image", OG_IMAGE);

    document
      .querySelectorAll('link[rel="canonical"], link[rel="alternate"][hreflang]')
      .forEach((el) => el.remove());
    if (seo.indexable) {
      setLink("canonical", seo.url);
      setLink("alternate", seo.url, "ar");
      setLink("alternate", seo.url, "x-default");
    }

    let script = document.getElementById("seo-jsonld");
    if (!script) {
      script = document.createElement("script");
      script.id = "seo-jsonld";
      script.type = "application/ld+json";
      document.head.appendChild(script);
    }
    script.textContent = JSON.stringify(jsonLdFor(seo));
  }, [pathname]);

  return null;
}
