import { StrictMode, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { AuthProvider } from "./auth/AuthContext";
import { startApiKeepAlive } from "./api/client";
import Seo from "./seo/Seo";
import App from "./App";
import "./theme/subject-colors.css";
import "./index.css";
import "./styles/maram-design.css";
import "./styles/page-shell.css";
import "./styles/tablet-responsive.css";

function Root() {
  useEffect(() => startApiKeepAlive(), []);
  return (
    <BrowserRouter>
      <Seo />
      <AuthProvider>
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
