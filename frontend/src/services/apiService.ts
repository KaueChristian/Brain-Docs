import { fileService } from "./fileService";

// Porta do backend local. Configurável por `VITE_API_BASE_URL` no build, para
// não exigir recompilar o app quando o uvicorn roda em outra porta.
export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

// Extensões que o backend de fato processa (ver `ingest_document` em
// backend/api/routes.py). Oferecer outras no diálogo só gera erro depois.
export const INGEST_EXTENSIONS = ["pdf", "txt", "csv", "json"];

/** A importação foi cancelada pelo usuário; o backend não manteve nada dela. */
export class IngestCancelledError extends Error {
  constructor() {
    super("Importação cancelada.");
    this.name = "IngestCancelledError";
  }
}

/** O backend recusou ou falhou ao indexar; ele já limpou o que tinha entrado. */
export class IngestFailedError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "IngestFailedError";
  }
}

/** O que a remoção apagou, como o backend relata (`DELETE /api/documents`). */
export interface RemocaoDocumento {
  filename: string;
  /** A indexação ainda estava em curso e foi interrompida. */
  indexacao_cancelada: boolean;
  fatias: number;
  pais: number;
  arquivo_original: boolean;
  planilha: boolean;
}

interface IngestFileResult {
  filename: string;
  status: string;
  message?: string;
  pages_processed?: number;
}

/**
 * O FastAPI devolve `detail` como string (HTTPException) ou como lista de
 * erros de validação (422). Sem este tratamento a lista virava "[object Object]".
 */
export const apiErrorMessage = (data: unknown, fallback: string): string => {
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => `${(d.loc ?? []).join(".")}: ${d.msg ?? JSON.stringify(d)}`)
      .join("; ");
  }
  return fallback;
};

/** Dados que o backend anexa a alguns eventos de etapa (ver `chat_stream`). */
export interface StageInfo {
  /** Em `roteado`: SEMANTIC, TABULAR ou HYBRID. */
  destination?: string;
  /** Em `gerando`: quantos trechos entraram no contexto do modelo. */
  fontes?: number;
  /** Em `analisando` (diferenciais #1, #4 e #5): a análise do acervo que a pergunta pediu. */
  analise?: TipoAnalise;
}

export interface SourceItem {
  content: string;
  filename: string;
  page?: number | string | null;
}

/*
 * Parecer estruturado e conferido (Etapa 3, PRM-2/PRM-3). Espelha
 * `backend/ai_engine/parecer.py` (`ParecerVerificado`); os nomes ficam como lá.
 * É o que o leitor de documentos (Etapa 4) usa para abrir o PDF na página
 * citada e desenhar o destaque (`verificacao.coordenadas`) — ver
 * `features/visualizador/marcacoes.ts`.
 */

export type EstadoEvidencia = "EVIDENCIA_DIRETA" | "APROXIMACAO_FUNDAMENTADA" | "ABSTENCAO";

/** Uma faixa (uma linha do trecho) na página, em coordenadas 0..1. */
export interface CaixaTrecho {
  pagina: number;
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

/** Onde o backend achou o trecho citado pelo modelo (ou que não achou). */
export interface LocalizacaoTrecho {
  situacao: "conferido" | "local_corrigido" | "nao_localizado" | "sem_trecho";
  arquivo_declarado: string;
  pagina_declarada?: number | null;
  paginas: number[];
  /** O texto do DOCUMENTO no lugar achado (não a cópia do modelo). */
  trecho_localizado?: string | null;
  cobertura: number;
  coordenadas: CaixaTrecho[];
}

export interface EvidenciaVerificada {
  /** Arquivo e página verdadeiros (já corrigidos, se o modelo errou). */
  arquivo: string;
  pagina?: number | null;
  trecho_citado: string;
  fundamento: string;
  verificacao: LocalizacaoTrecho;
}

export interface DesvioVerificado {
  /**
   * Só o sistema emite os seis últimos: `NORMA_FORA_DE_VIGENCIA` (diferencial #2 — revogada, vencida ou ainda não
   * vigente na data de referência), `NORMA_CITADA_AUSENTE` (diferencial #5 — o fundamento remete a uma norma que a
   * auditoria não tem), `EXIGENCIA_NAO_EVIDENCIADA` (diferencial #5 — a referência exige e o examinado não mostra),
   * `DIVERGENCIA_RECONCILIACAO` (diferencial #4 — a regra do documento aplicada às linhas da planilha) e
   * `SECAO_AUSENTE`/`SECAO_DIVERGENTE` (diferencial #4 — o documento contra o documento-modelo).
   */
  tipo:
    | "NAO_CONFORMIDADE"
    | "LACUNA"
    | "CITACAO_INEXISTENTE"
    | "NORMA_FORA_DE_VIGENCIA"
    | "NORMA_CITADA_AUSENTE"
    | "EXIGENCIA_NAO_EVIDENCIADA"
    | "DIVERGENCIA_RECONCILIACAO"
    | "SECAO_AUSENTE"
    | "SECAO_DIVERGENTE";
  descricao: string;
  arquivo?: string | null;
  pagina?: number | null;
  trecho_citado?: string | null;
  verificacao: LocalizacaoTrecho;
  /** `sistema`: acrescentado pelo código (ex.: citação inexistente que o modelo omitiu). */
  origem: "modelo" | "sistema";
}

export interface ParecerEstruturado {
  versao: number;
  estado: EstadoEvidencia;
  /** O que o modelo declarou; `null` quando o sistema se absteve sem chamar o modelo. */
  estado_declarado?: string | null;
  parecer: string;
  lacuna: string;
  base_normativa: EvidenciaVerificada[];
  desvios_materiais: DesvioVerificado[];
  relacao_evidencias: { arquivo: string; pagina?: number | null; conferido: boolean }[];
  /** Cada correção que o backend fez sobre o que o modelo disse. */
  ajustes: string[];
  referencias_nao_evidenciadas: string[];
  /** Diferencial #2: a data de referência e a situação de cada documento do contexto. `null` fora da verificação. */
  vigencia?: VigenciaDoParecer | null;
  /** Diferenciais #1, #4 e #5: a análise do acervo que a pergunta pediu (`ai_engine/analises.py`). `null` na consulta comum. */
  analise?: AnaliseDoParecer | null;
  origem: "modelo" | "sistema";
}

export type TipoAnalise = "completude" | "exigencias" | "reconciliacao" | "comparacao";

/** Uma ocorrência da varredura completa (diferencial #1), com a conferência do trecho no documento. */
export interface OcorrenciaVarredura {
  arquivo: string;
  pagina?: number | null;
  paginas: number[];
  rotulo: string;
  trecho: string;
  termos: string[];
  /** Coube na janela do modelo (a lista é completa mesmo quando a janela não é). */
  no_contexto: boolean;
  verificacao: LocalizacaoTrecho;
}

/** O papel do documento na análise: a regra (referência) ou o que se confere (examinado). */
export interface PapelNaAnalise {
  arquivo: string;
  papel: PapelDoDocumento;
  origem: "auditor" | "tipo" | "titulo" | "dados" | "padrao";
  motivo: string;
}

/**
 * O resultado da análise, como o backend o grava no parecer. Só o que a tela usa
 * é tipado; o resto (exigências, regras, seções) vai para o markdown do parecer.
 */
export interface AnaliseDoParecer {
  tipo: TipoAnalise;
  ocorrencias?: OcorrenciaVarredura[];
  unidades_avaliadas?: number;
  papeis?: PapelNaAnalise[];
  [campo: string]: unknown;
}

export type PapelDoDocumento = "referencia" | "examinado";

/** GOV-4 (Etapa 7): classificação RBAC de documentos e perfis de acesso. */
export type NivelAcesso = "publico" | "interno" | "confidencial" | "restrito";
export type PerfilAcesso = "leitor" | "auditor_junior" | "auditor_senior" | "administrador";

export interface CertificadoEliminacao {
  certificado_id: string;
  timestamp_iso: string;
  motivo: string;
  documentos_alvo: string[];
  doc_ids_alvo: string[];
  incluir_dossies: boolean;
  indexacoes_canceladas: string[];
  eliminados: {
    fatias: number;
    pais: number;
    arquivos_originais: number;
    planilhas: number;
    dossies: number;
  };
  dossies_eliminados: string[];
  verificacao_zero_residuo: boolean;
  certificado_sha256: string;
}

export interface VerificacaoCadeiaLogs {
  integro: boolean;
  total: number;
  ultimo_hash: string;
  erro?: string | null;
  sequencia_falha?: number | null;
}

export interface EventoGovernanca {
  seq: number;
  timestamp_iso: string;
  event_type: string;
  level: string;
  payload: Record<string, unknown>;
  prev_hash: string;
  entry_hash: string;
}

export interface RelatorioOrfaos {
  pais_orfaos_removidos: number;
  filhos_orfaos_removidos: number;
  coordenadas_orfas_removidas: number;
}

export type SituacaoVigencia = "vigente" | "revogado" | "encerrado" | "ainda_nao_vigente" | "indeterminado";

export interface VigenciaDoParecer {
  /** AAAA-MM-DD. */
  data_referencia: string;
  /** De onde veio a data: a pergunta, o cliente ou `hoje` (ninguém informou a data da transação). */
  origem: "pergunta" | "parametro" | "hoje";
  nota: string;
  itens: {
    arquivo: string;
    situacao: SituacaoVigencia;
    motivo: string;
    revogado_por: string;
    /** O arquivo do acervo que é a norma que a revogou, quando está lá. */
    sucessora?: string | null;
  }[];
  /** Normas em vigor trazidas ao contexto no lugar da revogada. */
  versoes: { substitui: string; em_vigor: string; trechos_trazidos: number }[];
  /** A verificação falhou: a vigência NÃO foi conferida. */
  erro?: string;
}

/** O que chega no fim do stream além das fontes e do ID do dossiê. */
export interface ParecerFinal {
  /** O parecer conferido, em markdown. Substitui o rascunho que veio nos `token`. */
  answer?: string;
  /** `null` na rota tabular (o agente Pandas não produz parecer estruturado). */
  parecer?: ParecerEstruturado | null;
}

export interface ChatStreamHandlers {
  onStage: (stage: ChatStage, info: StageInfo) => void;
  onToken: (text: string) => void;
  /** Fim do parecer, com os trechos que de fato entraram no contexto, o ID do dossiê e o parecer final. */
  onDone?: (sources: SourceItem[], queryId?: string, final?: ParecerFinal) => void;
  /** Interrompe a leitura do stream (botão de parar). */
  signal?: AbortSignal;
}

export type ChatStage =
  | "analisando"
  | "roteando"
  | "roteado"
  | "reescrevendo"
  | "buscando"
  | "calculando"
  | "gerando";

/** Texto mostrado ao usuário em cada etapa lenta anterior à geração. */
export const STAGE_LABELS: Record<ChatStage, string> = {
  analisando: "lendo o acervo inteiro da auditoria",
  roteando: "classificando a pergunta",
  roteado: "definindo a estratégia de consulta",
  reescrevendo: "reformulando a pergunta para a busca",
  buscando: "consultando o acervo indexado",
  calculando: "executando o cálculo sobre os dados",
  gerando: "redigindo o parecer",
};

/** O que cada análise do acervo fez, no fim da etapa "analisando" da trilha. */
export const ROTULO_ANALISE: Record<TipoAnalise, string> = {
  completude: "varredura completa",
  exigencias: "exigências conferidas",
  reconciliacao: "reconciliação em lote",
  comparacao: "comparação com o modelo",
};

interface StreamEvent extends StageInfo {
  type: "status" | "token" | "done" | "error";
  stage?: ChatStage;
  text?: string;
  detail?: string;
  sources?: SourceItem[];
  /** `null` quando o backend não conseguiu gravar o dossiê da consulta. */
  query_id?: string | null;
  /** No `done` (Etapa 3): o parecer conferido, que substitui o rascunho do stream. */
  answer?: string;
  parecer?: ParecerEstruturado | null;
}

export type AreaAtuacaoId =
  | "geral"
  | "contabil_financeira"
  | "licitacoes_contratos"
  | "compliance_lgpd"
  | "juridico_regulatorio"
  | "controladoria_interna";

export type EstiloParecerId = "padrao" | "executivo" | "detalhado";

export interface ModeloOllama {
  name: string;
  size_mb: number;
  e_embedding: boolean;
}

export interface ConfiguracoesSistema {
  llm_model: string;
  embedding_model: string;
  num_ctx: number;
  num_predict: number;
  relevance_min_score: number;
  lgpd_anonymization_enabled: boolean;
  rbac_default_level: NivelAcesso;
  ocr_deskew: boolean;
  ocr_denoise: boolean;
  ocr_binarize: boolean;
  area_atuacao: AreaAtuacaoId;
  estilo_parecer: EstiloParecerId;
  foco_profissional: string;
  instrucoes_adicionais: string;
}

export type AtualizacaoConfiguracoes = Partial<Omit<ConfiguracoesSistema, "embedding_model">>;

export interface ConfiguracoesSnapshot {
  configuracoes: ConfiguracoesSistema;
  padroes: ConfiguracoesSistema;
  catalogos: {
    areas_atuacao: Record<AreaAtuacaoId, { rotulo: string; resumo: string }>;
    estilos_parecer: Record<EstiloParecerId, { rotulo: string; resumo: string }>;
    modos_rigor: Record<string, { rotulo: string; limiar: number; resumo: string }>;
    niveis_acesso: NivelAcesso[];
  };
  modelos_ollama: ModeloOllama[];
}

/** O que o backend informa sobre os modelos e governança em uso (`GET /api/status`). */
export interface InfoBackend {
  llm: string;
  embeddings: string;
  num_ctx: number;
  num_predict: number;
  lgpd_anonimizacao?: boolean;
  perfis_rbac?: PerfilAcesso[];
  niveis_acesso?: NivelAcesso[];
  area_atuacao?: AreaAtuacaoId;
  estilo_parecer?: EstiloParecerId;
}

/*
 * Dossiê de reprodutibilidade (Etapa 2, Diferencial #3). Espelha os modelos de
 * `backend/data_processing/reproducibility.py`; os nomes ficam como lá para o
 * contrato ser conferível campo a campo.
 */

export type RotaConsulta = "SEMANTIC" | "TABULAR" | "HYBRID";

/** Trecho que entrou no contexto do modelo, com o texto e o hash dele. */
export interface DocumentoConsultado {
  filename: string;
  page?: number | string | null;
  pagina_inicial?: number | null;
  pagina_final?: number | null;
  content_sha256: string;
  content_preview: string;
  content: string;
}

export interface EtapaExecucao {
  etapa: string;
  duracao_ms: number;
  detalhes?: Record<string, unknown> | null;
}

export interface ParametrosExecucao {
  llm_model: string;
  embedding_model: string;
  temperature: number;
  num_ctx: number;
  num_predict: number;
  /** Vazio quando o modelo de síntese não foi chamado (TABULAR, abstenção). */
  system_prompt_sha256: string;
  llm_digest?: string | null;
  /** Etapa 3: JSON Schema da saída do modelo; ausente nos registros em texto livre. */
  formato_saida?: Record<string, unknown> | null;
}

/** `GET /api/reproducibility/{id}`: o dossiê e a conferência do selo feita agora. */
export interface Dossie {
  query_id: string;
  timestamp_iso: string;
  pergunta_original: string;
  historico: { role: string; content: string }[];
  pergunta_condensada?: string | null;
  destination: RotaConsulta;
  reasoning_roteamento: string;
  parametros: ParametrosExecucao;
  documentos_consultados: DocumentoConsultado[];
  system_prompt: string;
  resposta: string;
  foi_cortada: boolean;
  etapas: EtapaExecucao[];
  tempo_total_ms: number;
  tokens_prompt_estimados: number;
  tokens_resposta_estimados: number;
  dossie_sha256?: string | null;
  /** Etapa 3: o JSON que o modelo gerou e o parecer depois da conferência. */
  resposta_bruta?: string | null;
  parecer_estruturado?: ParecerEstruturado | null;
  /** `false`: o conteúdo não confere com o selo (alterado, ou anterior ao selo completo). */
  integridade_ok: boolean;
  /** GOV-4 (Etapa 7): perfil RBAC ativo na consulta. */
  perfil_acesso?: PerfilAcesso | null;
}

/** `POST /api/reproducibility/{id}/reexecute`: a consulta refeita, comparada à registrada. */
export interface RelatorioDeterminismo {
  query_id: string;
  modo: "mesmo_contexto" | "acervo_atual";
  timestamp_reexecucao: string;
  integridade_dossie_ok: boolean;
  respostas_identicas: boolean;
  /** Similaridade LEXICAL (difflib), não de significado. */
  taxa_similaridade: number;
  status_determinismo: "determinismo_estrito" | "determinismo_aproximado" | "divergencia_relevante";
  resposta_original: string;
  resposta_reexecutada: string;
  fontes_originais: string[];
  fontes_reexecutadas: string[];
  /** `null`: não se aplica (TABULAR não lê trechos). */
  fontes_alteradas?: boolean | null;
  prompt_sha256_original: string;
  prompt_sha256_reexecutado?: string | null;
  /** `null`: não houve prompt para comparar (TABULAR). */
  prompt_identico?: boolean | null;
  /** `false`: registro anterior à Etapa 3 refeito no formato de hoje — o sistema mudou. */
  formato_identico?: boolean | null;
  tempo_reexecucao_ms: number;
}

/** O backend não tem registro com este ID (404). */
export class DossieNaoEncontradoError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "DossieNaoEncontradoError";
  }
}

/** O registro não confere com o selo e a reexecução foi recusada (409). */
export class DossieAdulteradoError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "DossieAdulteradoError";
  }
}

export const apiService = {
  /**
   * Endereço do PDF indexado (`GET /api/documents/file`), para o leitor de
   * documentos (Etapa 4). É a cópia que a ingestão leu — a mesma de onde saíram
   * as coordenadas do destaque —, e não um arquivo do disco do usuário. Quem
   * busca é o pdf.js; 404 quer dizer que o documento saiu do acervo.
   */
  urlDoDocumento(fileName: string, perfilAcesso?: PerfilAcesso): string {
    const base = `${API_BASE_URL}/api/documents/file?filename=${encodeURIComponent(fileName)}`;
    return perfilAcesso ? `${base}&perfil_acesso=${encodeURIComponent(perfilAcesso)}` : base;
  },

  /**
   * Backend no ar e modelos em uso; `null` quando não responde. O nome do
   * modelo vem daqui para a tela não afirmar um modelo que não está rodando.
   */
  async status(): Promise<InfoBackend | null> {
    try {
      const res = await fetch(`${API_BASE_URL}/api/status`, {
        cache: "no-store",
        signal: AbortSignal.timeout(4000),
      });
      return res.ok ? await res.json() : null;
    } catch {
      return null;
    }
  },

  /**
   * Consome `/api/chat/stream` (Server-Sent Events) e entrega cada pedaço do
   * parecer assim que o modelo o gera, além da etapa corrente enquanto ainda
   * não há texto — a resposta leva de 30s a 2min e antes disso a tela ficava
   * parada, sem indicar se o sistema estava trabalhando.
   *
   * Desde a Etapa 3 os `token` são o RASCUNHO (o modelo gera JSON e o backend o
   * mostra em markdown enquanto chega). O parecer que vale — conferido contra
   * os documentos — vem no `done` e é o que esta função devolve.
   */
  async chatStream(
    question: string,
    history: { role: string; content: string }[],
    handlers: ChatStreamHandlers,
    /** REC-9: os documentos da auditoria. A consulta só usa estes; lista vazia = o sistema se abstém. */
    documentos: string[],
    /** Diferenciais #4 e #5: o papel que o auditor escolheu para um documento (os demais têm o papel padrão). */
    papeis?: Record<string, PapelDoDocumento>,
    /** GOV-4 (Etapa 7): perfil RBAC ativo na consulta. */
    perfilAcesso?: PerfilAcesso,
    /** Diferencial #2: data de referência opcional (AAAA-MM-DD) para conferência de vigência. */
    dataReferencia?: string,
  ): Promise<string> {
    const res = await fetch(`${API_BASE_URL}/api/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        history,
        documentos,
        ...(papeis && Object.keys(papeis).length ? { papeis } : {}),
        ...(perfilAcesso ? { perfil_acesso: perfilAcesso } : {}),
        ...(dataReferencia ? { data_referencia: dataReferencia } : {}),
      }),
      signal: handlers.signal,
    });

    if (!res.ok) {
      const data = await res.json().catch(() => null);
      throw new Error(apiErrorMessage(data, `Erro no chat (HTTP ${res.status})`));
    }
    if (!res.body) throw new Error("Resposta de streaming sem corpo.");

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let answer = "";
    let final: string | undefined;

    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });

      // Eventos SSE são separados por linha em branco; o último pedaço do
      // buffer pode estar incompleto e fica para a próxima leitura.
      const partes = buffer.split("\n\n");
      buffer = partes.pop() ?? "";

      for (const parte of partes) {
        const linha = parte.split("\n").find((l) => l.startsWith("data:"));
        if (!linha) continue;

        let evento: StreamEvent;
        try {
          evento = JSON.parse(linha.slice(5).trim());
        } catch {
          continue;
        }

        if (evento.type === "status" && evento.stage) {
          handlers.onStage(evento.stage, {
            destination: evento.destination,
            fontes: evento.fontes,
          });
        } else if (evento.type === "token" && evento.text) {
          answer += evento.text;
          handlers.onToken(evento.text);
        } else if (evento.type === "done") {
          if (evento.answer) final = evento.answer;
          handlers.onDone?.(evento.sources ?? [], evento.query_id ?? undefined, {
            answer: evento.answer,
            parecer: evento.parecer,
          });
        } else if (evento.type === "error") {
          throw new Error(evento.detail || "Falha ao gerar a resposta.");
        }
      }
    }

    const parecer = (final ?? answer).trim();
    if (!parecer) throw new Error("O modelo não retornou nenhuma resposta.");
    return parecer;
  },

  /**
   * BUG-UI-1: o endpoint recebe o CONTEÚDO do arquivo como multipart
   * (`files: list[UploadFile]`), não um caminho. O processo principal lê os
   * bytes do disco e eles seguem como upload, igual à UI web anterior.
   */
  async ingest(filePath: string, fileName: string): Promise<IngestFileResult> {
    const bytes = await fileService.readBytes(filePath);

    const formData = new FormData();
    formData.append("files", new Blob([bytes]), fileName);

    const res = await fetch(`${API_BASE_URL}/api/ingest`, {
      method: "POST",
      body: formData,
    });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(apiErrorMessage(data, `Erro na ingestão (HTTP ${res.status})`));

    // O endpoint responde 200 mesmo quando o arquivo falha; o status real de
    // cada arquivo vem em `results`.
    const result: IngestFileResult | undefined = data?.results?.[0];
    if (!result) throw new Error("Resposta de ingestão sem resultado.");
    if (result.status === "cancelled") throw new IngestCancelledError();
    if (result.status !== "success") {
      throw new IngestFailedError(result.message || "Falha ao processar o arquivo.");
    }
    return result;
  },

  /**
   * Remove o documento do acervo e, se a indexação dele ainda estiver em curso,
   * cancela-a. A resposta só chega depois que o backend apagou o arquivo de todos
   * os lugares onde ele deixa rastro (vetores, trechos, coordenadas e a cópia do
   * upload); 200 quer dizer "não resta nada de `fileName` no acervo". Repetir a
   * chamada é seguro.
   */
  async removerDocumento(fileName: string): Promise<RemocaoDocumento> {
    const res = await fetch(
      `${API_BASE_URL}/api/documents?filename=${encodeURIComponent(fileName)}`,
      { method: "DELETE" },
    );
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(apiErrorMessage(data, `Erro ao remover (HTTP ${res.status})`));
    return data as RemocaoDocumento;
  },

  /**
   * Diferenciais #4 e #5: o papel PADRÃO de cada documento nas análises (referência
   * ou examinado), com o motivo. A escolha do auditor fica no `docs.json` da auditoria.
   */
  async papeisDosDocumentos(nomes: string[]): Promise<PapelNaAnalise[]> {
    const busca = nomes.map((n) => `documentos=${encodeURIComponent(n)}`).join("&");
    const res = await fetch(`${API_BASE_URL}/api/documents/papeis?${busca}`);
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(apiErrorMessage(data, `Erro ao ler os papéis (HTTP ${res.status})`));
    return (data?.papeis ?? []) as PapelNaAnalise[];
  },

  /**
   * Etapa 2 (Diferencial #3): o dossiê de uma consulta, com o selo conferido
   * pelo backend nesta leitura (`integridade_ok`). Falha de rede sobe como
   * `TypeError`, como nas demais chamadas.
   */
  async obterDossieReprodutibilidade(queryId: string): Promise<Dossie> {
    const res = await fetch(`${API_BASE_URL}/api/reproducibility/${encodeURIComponent(queryId)}`, {
      cache: "no-store",
    });
    const data = await res.json().catch(() => null);
    if (res.status === 404) throw new DossieNaoEncontradoError(apiErrorMessage(data, "Registro não encontrado."));
    if (!res.ok) throw new Error(apiErrorMessage(data, `Erro ao buscar dossiê (HTTP ${res.status})`));
    return data as Dossie;
  },

  /**
   * Etapa 2: refaz uma consulta registrada e a compara com o registro. A tela
   * usa `acervo_atual` ("o acervo mudou desde a consulta?"); `mesmo_contexto`
   * reenvia o prompt gravado e mede o determinismo do modelo.
   */
  async reexecutarConsulta(
    queryId: string,
    modo: "mesmo_contexto" | "acervo_atual" = "mesmo_contexto",
  ): Promise<RelatorioDeterminismo> {
    const res = await fetch(`${API_BASE_URL}/api/reproducibility/${encodeURIComponent(queryId)}/reexecute`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ modo }),
    });
    const data = await res.json().catch(() => null);
    if (res.status === 404) throw new DossieNaoEncontradoError(apiErrorMessage(data, "Registro não encontrado."));
    if (res.status === 409) throw new DossieAdulteradoError(apiErrorMessage(data, "O registro não confere."));
    if (!res.ok) throw new Error(apiErrorMessage(data, `Erro ao reexecutar consulta (HTTP ${res.status})`));
    return data as RelatorioDeterminismo;
  },

  /**
   * Etapa 2: Exporta o laudo probatório em Markdown da consulta.
   */
  async exportarLaudoMarkdown(queryId: string): Promise<string> {
    const res = await fetch(`${API_BASE_URL}/api/reproducibility/${encodeURIComponent(queryId)}/export`);
    if (!res.ok) {
      const data = await res.json().catch(() => null);
      throw new Error(apiErrorMessage(data, `Erro ao exportar laudo (HTTP ${res.status})`));
    }
    return await res.text();
  },

  /** GOV-4 (Etapa 7): classificação RBAC dos documentos do acervo. */
  async classificacoesDosDocumentos(nomes?: string[]): Promise<Record<string, NivelAcesso>> {
    const busca = nomes && nomes.length
      ? "?" + nomes.map((n) => `documentos=${encodeURIComponent(n)}`).join("&")
      : "";
    const res = await fetch(`${API_BASE_URL}/api/documents/classificacoes${busca}`, { cache: "no-store" });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(apiErrorMessage(data, `Erro ao ler classificações (HTTP ${res.status})`));
    return (data?.classificacoes ?? {}) as Record<string, NivelAcesso>;
  },

  /** GOV-4 (Etapa 7): reclassifica um documento no ChromaDB e docstore sem reindexar. */
  async atualizarClassificacaoDocumento(filename: string, nivel_acesso: NivelAcesso): Promise<void> {
    const res = await fetch(`${API_BASE_URL}/api/documents/classificacao`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filename, nivel_acesso }),
    });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(apiErrorMessage(data, `Erro ao atualizar classificação (HTTP ${res.status})`));
  },

  /** Lista documentos atualmente indexados no backend + suas classificações RBAC. */
  async listarDocumentosIndexados(): Promise<{
    indexados: string[];
    em_indexacao: string[];
    classificacoes: Record<string, NivelAcesso>;
  }> {
    const res = await fetch(`${API_BASE_URL}/api/documents`, { cache: "no-store" });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(apiErrorMessage(data, `Erro ao listar documentos (HTTP ${res.status})`));
    return {
      indexados: data?.indexados ?? [],
      em_indexacao: data?.em_indexacao ?? [],
      classificacoes: data?.classificacoes ?? {},
    };
  },

  /** GOV-4 (Etapa 7): rotina administrativa de Direito ao Esquecimento (LGPD Art. 18, VI). */
  async executarDireitoEsquecimento(params: {
    filenames?: string[];
    doc_ids?: string[];
    motivo?: string;
    incluir_dossies?: boolean;
  }): Promise<CertificadoEliminacao> {
    const res = await fetch(`${API_BASE_URL}/api/governance/erasure`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
    });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(apiErrorMessage(data, `Erro ao eliminar dados (HTTP ${res.status})`));
    return data as CertificadoEliminacao;
  },

  /** REC-7 (Etapa 7): detecta e remove órfãos entre ChromaDB, docstore e coordenadas. */
  async reconciliarOrfaos(): Promise<RelatorioOrfaos> {
    const res = await fetch(`${API_BASE_URL}/api/governance/reconcile-orphans`, { method: "POST" });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(apiErrorMessage(data, `Erro ao reconciliar órfãos (HTTP ${res.status})`));
    return data as RelatorioOrfaos;
  },

  /** GOV-4 (Etapa 7): log estruturado encadeado + verificação ao vivo da cadeia SHA-256. */
  async listarLogsGovernanca(
    limit = 100,
    eventType?: string,
  ): Promise<{ cadeia: VerificacaoCadeiaLogs; items: EventoGovernanca[] }> {
    const qs = new URLSearchParams({ limit: String(limit) });
    if (eventType) qs.set("event_type", eventType);
    const res = await fetch(`${API_BASE_URL}/api/governance/logs?${qs.toString()}`, { cache: "no-store" });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(apiErrorMessage(data, `Erro ao ler logs de governança (HTTP ${res.status})`));
    return data as { cadeia: VerificacaoCadeiaLogs; items: EventoGovernanca[] };
  },

  /** Configurações operacionais ativas, catálogos, padrões de fábrica e modelos instalados no Ollama. */
  async obterConfiguracoes(): Promise<ConfiguracoesSnapshot> {
    const res = await fetch(`${API_BASE_URL}/api/settings`, { cache: "no-store" });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(apiErrorMessage(data, `Erro ao ler configurações (HTTP ${res.status})`));
    return data as ConfiguracoesSnapshot;
  },

  /** Aplica em tempo real e persiste configurações operacionais e área de atuação no backend. */
  async atualizarConfiguracoes(patch: AtualizacaoConfiguracoes): Promise<ConfiguracoesSnapshot> {
    const res = await fetch(`${API_BASE_URL}/api/settings`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(apiErrorMessage(data, `Erro ao salvar configurações (HTTP ${res.status})`));
    return data as ConfiguracoesSnapshot;
  },

  /** Restaura todas as configurações operacionais do backend aos padrões de fábrica. */
  async restaurarConfiguracoes(): Promise<ConfiguracoesSnapshot> {
    const res = await fetch(`${API_BASE_URL}/api/settings/reset`, { method: "POST" });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(apiErrorMessage(data, `Erro ao restaurar configurações (HTTP ${res.status})`));
    return data as ConfiguracoesSnapshot;
  },
};
