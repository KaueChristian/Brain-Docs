import { useEffect, useRef } from "react";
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

  // A conversa que a tela já tem em memória. Quando a primeira pergunta cria a
  // conversa, a URL passa a apontar para ela com a consulta ainda em curso:
  // recarregar do disco nesse momento fecharia o leitor e trocaria o estado
  // que a consulta está alimentando.
  const naTela = useRef(currentAudit);
  useEffect(() => {
    naTela.current = currentAudit;
  }, [currentAudit]);

  useEffect(() => {
    if (!params.audit) {
      // /app sem auditoria (a marca do cabeçalho): volta para a tela inicial.
      fecharVisualizador();
      setCurrentAudit(undefined);
      return;
    }

    const atual = naTela.current;
    if (atual && atual.meta.id === params.audit && atual.conversaId === params.conversa) return;

    // O leitor mostra as citações de um parecer DESTA conversa: ao trocar de
    // conversa ou de auditoria ele fecha.
    fecharVisualizador();

    let ativo = true;
    auditService.getAudit(params.audit, params.conversa).then((audit) => {
      if (ativo) setCurrentAudit(audit);
    });
    return () => {
      ativo = false;
    };
  }, [params.audit, params.conversa, setCurrentAudit, fecharVisualizador]);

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
