import type { ChatStage, PapelDoDocumento, ParecerEstruturado } from "@/services/apiService";

/** Uma etapa concluída da consulta, como ficou registrada junto do parecer. */
export interface EtapaRegistrada {
  etapa: ChatStage;
  ms: number;
  detalhe?: string;
}

/**
 * Trecho que entrou no contexto do modelo. Só arquivo e página: o conteúdo do
 * documento-pai tem milhares de caracteres e já está no índice — duplicá-lo em
 * cada `cont.json` só incharia o histórico.
 */
export interface FonteConsultada {
  arquivo: string;
  pagina?: number | string | null;
}

export interface AuditMessage {
  /** `aviso` é nota local da tela (ex.: consulta interrompida): nunca é
   *  gravado nem enviado ao backend como histórico. */
  role: "ai" | "user" | "error" | "aviso";
  content: string;
  /** Trilha da consulta que produziu este parecer (só em `ai`). */
  trilha?: EtapaRegistrada[];
  /** Trechos entregues ao modelo como contexto (só em `ai`). */
  fontes?: FonteConsultada[];
  /** Documentos citados em `fontes` que o usuário removeu do acervo depois do
   *  parecer. O parecer fica na tela, mas deixa de ser reenviado ao modelo como
   *  histórico (ver `historicoParaBackend`). */
  docsRemovidos?: string[];
  /** Identificador do dossiê de reprodutibilidade no backend (Etapa 2, Diferencial #3). */
  queryId?: string;
  /** A consulta terminou, mas o backend não conseguiu gravar o dossiê (`query_id:
   *  null` no fim do stream). Sem esta marca, "falhou ao registrar" seria
   *  indistinguível de "parecer anterior ao registro", que também não tem `queryId`. */
  registroFalhou?: boolean;
  /** Etapa 3 (PRM-3): o parecer estruturado e conferido — estado da evidência,
   *  cada trecho citado com arquivo, página e coordenadas. É o que a Etapa 4 vai
   *  usar para abrir o PDF e destacar o trecho. Ausente nos pareceres anteriores
   *  e na rota tabular. */
  parecer?: ParecerEstruturado;
}

/** Uma conversa da auditoria, como aparece na barra lateral (`conversas.json`). */
export interface ConversaMeta {
  id: string;
  /** A primeira pergunta, numa linha só. */
  titulo: string;
  criada: Date;
  /** Última mensagem gravada: ordena a lista. */
  atualizada: Date;
}

export interface AuditMeta {
  id: string;
  name: string;
  docs: number;
  date: Date;
  /** Conversas da auditoria. Todas consultam o mesmo acervo (`docs.json`);
   *  nenhuma enxerga o histórico das outras. */
  conversas: ConversaMeta[];
}

export interface AuditDoc {
  id: string;
  name: string;
  /** Páginas processadas na ingestão (só PDF). Ausente nos documentos
   *  importados antes de a tela guardar esse número. */
  paginas?: number;
  /** Diferenciais #4 e #5: o papel que o AUDITOR escolheu para o documento nesta
   *  auditoria. Ausente = o papel padrão, que o backend calcula (`GET /api/documents/papeis`). */
  papel?: PapelDoDocumento;
}

export interface Audit {
  meta: AuditMeta;
  /** Conversa aberta. Ausente na tela de nova conversa: ela só é criada
   *  (e ganha título) quando a primeira pergunta é enviada. */
  conversaId?: string;
  /** Mensagens da conversa aberta (vazia numa conversa nova). */
  contents: AuditMessage[];
  docs: AuditDoc[];
}
