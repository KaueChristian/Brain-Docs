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
}

export interface SourceItem {
  content: string;
  filename: string;
  page?: number | string | null;
}

export interface ChatStreamHandlers {
  onStage: (stage: ChatStage, info: StageInfo) => void;
  onToken: (text: string) => void;
  /** Fim do parecer, com os trechos que de fato entraram no contexto e o ID do dossiê. */
  onDone?: (sources: SourceItem[], queryId?: string) => void;
  /** Interrompe a leitura do stream (botão de parar). */
  signal?: AbortSignal;
}

export type ChatStage =
  | "roteando"
  | "roteado"
  | "reescrevendo"
  | "buscando"
  | "calculando"
  | "gerando";

/** Texto mostrado ao usuário em cada etapa lenta anterior à geração. */
export const STAGE_LABELS: Record<ChatStage, string> = {
  roteando: "classificando a pergunta",
  roteado: "definindo a estratégia de consulta",
  reescrevendo: "reformulando a pergunta para a busca",
  buscando: "consultando o acervo indexado",
  calculando: "executando o cálculo sobre os dados",
  gerando: "redigindo o parecer",
};

interface StreamEvent extends StageInfo {
  type: "status" | "token" | "done" | "error";
  stage?: ChatStage;
  text?: string;
  detail?: string;
  sources?: SourceItem[];
  /** `null` quando o backend não conseguiu gravar o dossiê da consulta. */
  query_id?: string | null;
}

/** O que o backend informa sobre os modelos em uso (`GET /api/status`). */
export interface InfoBackend {
  llm: string;
  embeddings: string;
  num_ctx: number;
  num_predict: number;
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
  /** `false`: o conteúdo não confere com o selo (alterado, ou anterior ao selo completo). */
  integridade_ok: boolean;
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
   */
  async chatStream(
    question: string,
    history: { role: string; content: string }[],
    handlers: ChatStreamHandlers,
  ): Promise<string> {
    const res = await fetch(`${API_BASE_URL}/api/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, history }),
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
          handlers.onDone?.(evento.sources ?? [], evento.query_id ?? undefined);
        } else if (evento.type === "error") {
          throw new Error(evento.detail || "Falha ao gerar a resposta.");
        }
      }
    }

    if (!answer.trim()) throw new Error("O modelo não retornou nenhuma resposta.");
    return answer.trim();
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
};
