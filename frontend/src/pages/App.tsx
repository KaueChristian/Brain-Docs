import { useEffect } from "react";
import { NoCurrentAudit } from "@/features/home/NoCurrentAudit";
import { QueryTerminal } from "@/features/home/QueryTerminal";
import { useParams } from "react-router-dom";
import { useCurrentAudit } from "@/context/CurrentAuditContext";
import { useLoadedDocs } from "@/context/LoadedDocsContext";
import { auditService } from "@/services/auditService";

export const AppPage = () => {
  const { currentAudit, setCurrentAudit } = useCurrentAudit();
  const { setLoadedDocs } = useLoadedDocs();
  
  const params = useParams();
  useEffect(() => {
    if (!params.audit) {
      // /app sem auditoria (a marca do cabeçalho): volta para a tela inicial.
      setCurrentAudit(undefined);
      setLoadedDocs([]);
      return;
    }

    auditService.getAudit(params.audit).then(audit => {
        setCurrentAudit(audit);
        setLoadedDocs([]);
      })
    
  }, [params.audit]);

  return (
    <div className="h-full">
      {currentAudit ? (
        <div className="flex h-full">
          <QueryTerminal />
          {/* <DocumentViewer /> TO-DO: IMPLEMENT LATER */}
        </div>
      ) : (
        <NoCurrentAudit />
      )}
    </div>
  );
};
