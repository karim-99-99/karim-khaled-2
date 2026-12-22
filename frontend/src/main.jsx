import { StrictMode, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { AuthProvider } from "./auth/AuthContext";
import { startApiKeepAlive } from "./api/client";
import GoogleTagManager from "./components/GoogleTagManager";
import PurchaseTracker from "./components/PurchaseTracker";
import ScrollToTop from "./components/ScrollToTop";
import Seo from "./seo/Seo";
import App from "./App";
import "./theme/subject-colors.css";
import "./index.css";
import "./styles/maram-design.css";
import "./styles/page-shell.css";
import "./styles/tablet-responsive.css";

function Root() {
  useEffect(() => {
    try {
      window.history.scrollRestoration = "manual";
    } catch {
      /* ignore */
    }
    return startApiKeepAlive();
  }, []);
  return (
    <BrowserRouter>
      <ScrollToTop />
      <Seo />
      <GoogleTagManager />
      <AuthProvider>
        <PurchaseTracker />
        <App />
      </AuthProvider>
    </BrowserRouter>
  );
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
