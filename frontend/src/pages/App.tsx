import { useEffect } from "react";
import { NoCurrentAudit } from "@/features/home/NoCurrentAudit";
import { QueryTerminal } from "@/features/home/QueryTerminal";
import { DualPaneLayout } from "@/layouts/DualPaneLayout";
import { useParams } from "react-router-dom";
import { useCurrentAudit } from "@/context/CurrentAuditContext";
import { useVisualizador } from "@/context/visualizadorContext";
import { auditService } from "@/services/auditService";

export const AppPage = () => {
  const { currentAudit, setCurrentAudit } = useCurrentAudit();
  const { fechar: fecharVisualizador } = useVisualizador();

  const params = useParams();
  useEffect(() => {
    // O leitor mostra as citações de um parecer DESTA auditoria: ao trocar de
    // auditoria (ou voltar à tela inicial) ele fecha.
    fecharVisualizador();

    if (!params.audit) {
      // /app sem auditoria (a marca do cabeçalho): volta para a tela inicial.
      setCurrentAudit(undefined);
      return;
    }

    auditService.getAudit(params.audit).then(audit => {
        setCurrentAudit(audit);
      })

  }, [params.audit, setCurrentAudit, fecharVisualizador]);

  return (
    <div className="h-full">
      {currentAudit ? (
        <DualPaneLayout>
          <QueryTerminal />
        </DualPaneLayout>
      ) : (
        <NoCurrentAudit />
      )}
    </div>
  );
};
