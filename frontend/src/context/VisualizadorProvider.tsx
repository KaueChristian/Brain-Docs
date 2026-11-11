import { useCallback, useMemo, useState, type ReactNode } from "react";
import { VisualizadorContext, type EstadoVisualizador, type Visualizador } from "./visualizadorContext";

/**
 * Estado do leitor de documentos (Etapa 4): qual documento está aberto e qual
 * trecho citado está em foco.
 *
 * Fica acima da conversa e da barra lateral porque os três falam com ele: o
 * parecer abre a citação, a lista de documentos abre o arquivo e a remoção de um
 * documento o fecha. O leitor só mostra o que está aqui — ele não descobre nada
 * sozinho, e a página em que o usuário está lendo é estado dele, não deste
 * contexto (senão a conversa inteira renderizaria a cada rolagem do PDF).
 */
export function VisualizadorProvider({ children }: { children: ReactNode }) {
  const [estado, setEstado] = useState<EstadoVisualizador>();

  const abrirDocumento = useCallback<Visualizador["abrirDocumento"]>((arquivo, opcoes) => {
    setEstado((atual) => ({
      arquivo,
      pagina: opcoes?.pagina,
      marcacoes: opcoes?.marcacoes ?? [],
      ativa: undefined,
      pedido: (atual?.pedido ?? 0) + 1,
      rolarConversa: false,
    }));
  }, []);

  const abrirMarcacao = useCallback<Visualizador["abrirMarcacao"]>((marcacoes, id, opcoes) => {
    const alvo = marcacoes.find((m) => m.id === id);
    if (!alvo) return;
    setEstado((atual) => ({
      arquivo: alvo.arquivo,
      marcacoes,
      ativa: id,
      pedido: (atual?.pedido ?? 0) + 1,
      rolarConversa: opcoes?.rolarConversa ?? false,
    }));
  }, []);

  const selecionarMarcacao = useCallback<Visualizador["selecionarMarcacao"]>((id) => {
    setEstado((atual) => {
      const alvo = atual?.marcacoes.find((m) => m.id === id);
      if (!atual || !alvo) return atual;
      return { ...atual, arquivo: alvo.arquivo, pagina: undefined, ativa: id, pedido: atual.pedido + 1, rolarConversa: true };
    });
  }, []);

  const fechar = useCallback(() => setEstado(undefined), []);

  const esquecerDocumento = useCallback<Visualizador["esquecerDocumento"]>((arquivo) => {
    setEstado((atual) => {
      if (!atual) return atual;
      if (atual.arquivo === arquivo) return undefined;
      const marcacoes = atual.marcacoes.filter((m) => m.arquivo !== arquivo);
      return marcacoes.length === atual.marcacoes.length ? atual : { ...atual, marcacoes };
    });
  }, []);

  const valor = useMemo<Visualizador>(
    () => ({ estado, abrirDocumento, abrirMarcacao, selecionarMarcacao, fechar, esquecerDocumento }),
    [estado, abrirDocumento, abrirMarcacao, selecionarMarcacao, fechar, esquecerDocumento],
  );

  return <VisualizadorContext.Provider value={valor}>{children}</VisualizadorContext.Provider>;
}
