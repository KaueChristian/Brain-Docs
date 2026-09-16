import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./App.css";
import App from "./App";
import { LoadedDocsProvider } from "./context/LoadedDocsContext";
import { CurrentAuditProvider } from "./context/CurrentAuditContext";
import { AuditsResumedProvider } from "./context/AuditsResumedContext";
import { OpenDocsProvider } from "./context/OpenFileContext";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <OpenDocsProvider>
      <AuditsResumedProvider>
        <CurrentAuditProvider>
          <LoadedDocsProvider>
            <App />
          </LoadedDocsProvider>
        </CurrentAuditProvider>
      </AuditsResumedProvider>
    </OpenDocsProvider>
  </StrictMode>,
);
