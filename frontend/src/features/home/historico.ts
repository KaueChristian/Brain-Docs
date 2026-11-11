import type { AuditMessage } from "@/types/audit";

/**
 * Marca como "fonte removida" os pareceres que consultaram `arquivo`.
 *
 * O parecer continua visível (é o registro do que foi dito na época), mas passa
 * a carregar `docsRemovidos`, que o tira do histórico enviado ao modelo.
 * Devolve a MESMA lista quando nada mudou, para quem chama poder pular a
 * gravação em disco.
 */
export const marcarFonteRemovida = (contents: AuditMessage[], arquivo: string): AuditMessage[] => {
  let mudou = false;
  const marcadas = contents.map((m) => {
    if (m.role !== "ai" || !m.fontes?.some((f) => f.arquivo === arquivo)) return m;
    if (m.docsRemovidos?.includes(arquivo)) return m;
    mudou = true;
    return { ...m, docsRemovidos: [...(m.docsRemovidos ?? []), arquivo] };
  });
  return mudou ? marcadas : contents;
};

/**
 * Histórico que vai ao backend junto da pergunta.
 *
 * Um parecer que se apoiou em documento removido carrega no próprio texto fatos
 * desse documento. Reenviá-lo como histórico faria o modelo "lembrar" de um
 * arquivo que não existe mais no acervo — e responder com segurança sobre ele.
 * Sai o parecer e a pergunta que o originou (mantém a alternância
 * pergunta/resposta que a condensação da pergunta espera).
 *
 * `aviso` e `error` são notas da tela, não conversa, e nunca são enviados. O
 * `error` ia como se fosse uma pergunta do usuário ("O backend não respondeu
 * em ..."), e o modelo o recebia como tal (CTX-2, Etapa 3).
 */
export const historicoParaBackend = (contents: AuditMessage[]): { role: string; content: string }[] => {
  const uteis = contents.filter((m) => m.role === "user" || m.role === "ai");
  const descartar = new Set<number>();

  uteis.forEach((m, i) => {
    if (m.role === "ai" && m.docsRemovidos?.length) {
      descartar.add(i);
      for (let j = i - 1; j >= 0; j--) {
        if (uteis[j].role === "user") {
          descartar.add(j);
          break;
        }
        if (uteis[j].role === "ai") break;
      }
    }
  });

  return uteis
    .filter((_, i) => !descartar.has(i))
    .map((m) => ({ role: m.role === "ai" ? "ai" : "user", content: m.content }));
};
