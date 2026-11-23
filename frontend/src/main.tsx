import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./App.css";
import App from "./App";
import { CurrentAuditProvider } from "./context/CurrentAuditContext";
import { AuditsResumedProvider } from "./context/AuditsResumedContext";
import { ThemeProvider } from "./context/ThemeProvider";
import { PerfilAcessoProvider } from "./context/PerfilAcessoProvider";
import { PreferenciasProvider } from "./context/PreferenciasProvider";
import { VisualizadorProvider } from "./context/VisualizadorProvider";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider>
      <PerfilAcessoProvider>
        <PreferenciasProvider>
          <VisualizadorProvider>
            <AuditsResumedProvider>
              <CurrentAuditProvider>
                <App />
              </CurrentAuditProvider>
            </AuditsResumedProvider>
          </VisualizadorProvider>
        </PreferenciasProvider>
      </PerfilAcessoProvider>
    </ThemeProvider>
  </StrictMode>,
);
