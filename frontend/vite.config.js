import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { noscriptHtml, renderBootScript, renderStaticHead, robotsTxt, sitemapXml } from "./src/seo/site.js";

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
