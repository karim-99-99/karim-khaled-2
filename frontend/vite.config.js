import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { noscriptHtml, renderBootScript, renderStaticHead, robotsTxt, sitemapXml } from "./src/seo/site.js";

const APP_PREFIXES = [
  "/login",
  "/register",
  "/forgot-password",
  "/reset-password",
  "/complete-profile",
  "/activate",
  "/profile",
  "/auth/",
  "/about",
  "/pricing",
  "/terms",
  "/privacy",
  "/refund-policy",
  "/contact",
  "/courses",
  "/lessons/",
  "/sections/",
  "/tests",
  "/exam/",
  "/results",
  "/schedule",
  "/subscription",
  "/daily-tasks",
  "/smart-plan",
  "/teacher",
  "/admin",
];

function knownAppPath(url) {
  if (url === "/" || url === "/index.html") return true;
  if (url.includes(".")) return true;
  if (url.startsWith("/api") || url.startsWith("/src") || url.startsWith("/@") || url.startsWith("/node_modules")) return true;
  return APP_PREFIXES.some((prefix) => url === prefix || url.startsWith(prefix.endsWith("/") ? prefix : `${prefix}/`) || url === prefix.replace(/\/$/, ""));
}

function seoPlugin() {
  return {
    name: "maram-seo",
    transformIndexHtml(html) {
      const head = `${renderStaticHead()}\n    <script>${renderBootScript()}</script>`;
      return html
        .replace(/<!--seo-head-->[\s\S]*?<!--\/seo-head-->/, `<!--seo-head-->\n    ${head}\n    <!--/seo-head-->`)
        .replace(/<!--seo-noscript-->[\s\S]*?<!--\/seo-noscript-->/, noscriptHtml());
    },
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const url = req.url?.split("?")[0];
        if (url === "/robots.txt") {
          res.setHeader("Content-Type", "text/plain; charset=utf-8");
          res.end(robotsTxt());
          return;
        }
        if (url === "/sitemap.xml") {
          res.setHeader("Content-Type", "application/xml; charset=utf-8");
          res.end(sitemapXml());
          return;
        }
        if (url && !knownAppPath(url) && (req.headers.accept || "").includes("text/html")) {
          res.statusCode = 404;
          res.setHeader("Content-Type", "text/html; charset=utf-8");
          res.end("<!doctype html><html lang=\"ar\" dir=\"rtl\"><meta charset=\"utf-8\"><title>الصفحة غير موجودة</title><body><h1>الصفحة غير موجودة</h1><p>الرابط غير صحيح، أو الصفحة نُقلت.</p><p><a href=\"/\">العودة للرئيسية</a></p></body></html>");
          return;
        }
        next();
      });
    },
    generateBundle() {
      this.emitFile({ type: "asset", fileName: "robots.txt", source: robotsTxt() });
      this.emitFile({ type: "asset", fileName: "sitemap.xml", source: sitemapXml() });
    },
  };
}

export default defineConfig({
  plugins: [react(), seoPlugin()],
  server: {
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8010",
        changeOrigin: true,
      },
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes("node_modules/katex")) return "katex";
          if (
            id.includes("node_modules/react-dom") ||
            id.includes("node_modules/react-router") ||
            id.includes("node_modules/react/") ||
            id.includes("node_modules/axios")
          ) {
            return "vendor";
          }
        },
      },
    },
  },
});
