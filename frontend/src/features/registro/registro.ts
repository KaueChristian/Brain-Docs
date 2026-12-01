import { useEffect, useState } from "react";
import {
  apiService,
  DossieNaoEncontradoError,
  type Dossie,
  type RelatorioDeterminismo,
} from "@/services/apiService";
import type { AuditMessage } from "@/types/audit";
import { formatarTempo } from "@/features/home/trilha";

/*
 * Registro da consulta (Etapa 2, Diferencial #3) do jeito que a tela fala dele.
 *
 * O backend chama de "dossiê", com selo SHA-256, `integridade_ok`, rota
 * SEMANTIC/TABULAR... A tela fala com auditor: "registro", "íntegro", "não
 * confere", "código de verificação". Os nomes técnicos só aparecem no anexo
 * técnico do laudo.
 */

/** O que a tela sabe do registro de uma consulta que tem `queryId`. */
export type EstadoRegistro =
  | { tipo: "carregando" }
  | { tipo: "integro"; dossie: Dossie }
  | { tipo: "nao_confere"; dossie: Dossie }
  | { tipo: "nao_encontrado" }
  | { tipo: "indisponivel"; motivo: string };

/** De onde vem o selo de um parecer, olhando só o `cont.json`. */
export type SituacaoParecer =
  | { tipo: "registrado"; queryId: string }
  /** O parecer saiu, mas o backend não gravou o dossiê (`query_id: null`). */
  | { tipo: "falhou" }
  /** Parecer emitido antes de o registro existir. */
  | { tipo: "sem_registro" };

export const situacaoDoParecer = (m: AuditMessage): SituacaoParecer =>
  m.queryId
    ? { tipo: "registrado", queryId: m.queryId }
    : m.registroFalhou
      ? { tipo: "falhou" }
      : { tipo: "sem_registro" };

/** Uma consulta registrada da auditoria, como o `cont.json` a conhece. */
export interface ConsultaDaAuditoria {
  queryId: string;
  /** A pergunta que originou o parecer (a mensagem do usuário logo antes). */
  pergunta: string;
}

/**
 * As consultas REGISTRADAS desta auditoria, da mais recente para a mais antiga.
 * O backend guarda o histórico de todas as auditorias junto (sem dono); o que
 * é "desta auditoria" é o que o `cont.json` dela aponta por `queryId`.
 */
export const consultasDaAuditoria = (contents: AuditMessage[]): ConsultaDaAuditoria[] => {
  const consultas: ConsultaDaAuditoria[] = [];
  contents.forEach((m, i) => {
    if (m.role !== "ai" || !m.queryId) return;
    let pergunta = "";
    for (let j = i - 1; j >= 0; j--) {
      if (contents[j].role === "user") {
        pergunta = contents[j].content;
        break;
      }
    }
    consultas.push({ queryId: m.queryId, pergunta });
  });
  return consultas.reverse();
};

// Uma leitura por consulta enquanto o app está aberto: o dossiê é gravado uma
// vez só e não muda. Quem precisa da conferência do selo feita AGORA (o laudo,
// a lista de consultas) pede `fresco`.
const cache = new Map<string, Promise<Dossie>>();

export const carregarDossie = (queryId: string, { fresco = false } = {}): Promise<Dossie> => {
  const guardado = cache.get(queryId);
  if (guardado && !fresco) return guardado;

  const leitura = apiService.obterDossieReprodutibilidade(queryId);
  cache.set(queryId, leitura);
  // Falha (backend fora do ar) não fica guardada: a próxima leitura tenta de novo.
  leitura.catch(() => {
    if (cache.get(queryId) === leitura) cache.delete(queryId);
  });
  return leitura;
};

const estadoDoDossie = (dossie: Dossie): EstadoRegistro =>
  dossie.integridade_ok ? { tipo: "integro", dossie } : { tipo: "nao_confere", dossie };

const estadoDoErro = (erro: unknown): EstadoRegistro =>
  erro instanceof DossieNaoEncontradoError
    ? { tipo: "nao_encontrado" }
    : {
        tipo: "indisponivel",
        motivo: erro instanceof TypeError ? "O sistema ainda está indisponível." : (erro as Error).message,
      };

export const lerRegistro = async (queryId: string, opcoes?: { fresco?: boolean }): Promise<EstadoRegistro> => {
  try {
    return estadoDoDossie(await carregarDossie(queryId, opcoes));
  } catch (erro) {
    return estadoDoErro(erro);
  }
};

/**
 * Estado do registro de uma consulta, lido do backend. `tentarDeNovo` relê sem
 * cache (usado quando o backend estava fora do ar).
 */
export const useRegistro = (queryId: string, { fresco = false } = {}) => {
  const [lido, setLido] = useState<{ chave: string; estado: EstadoRegistro }>();
  const [tentativa, setTentativa] = useState(0);
  const chave = `${queryId}#${tentativa}`;

  useEffect(() => {
    let ativo = true;
    lerRegistro(queryId, { fresco: fresco || tentativa > 0 }).then((estado) => {
      if (ativo) setLido({ chave, estado });
    });
    return () => {
      ativo = false;
    };
  }, [queryId, tentativa, fresco, chave]);

  // Enquanto a leitura desta chave não volta, é "carregando" — sem setState
  // síncrono no efeito.
  const estado: EstadoRegistro = lido?.chave === chave ? lido.estado : { tipo: "carregando" };
  return { estado, tentarDeNovo: () => setTentativa((t) => t + 1) };
};

/* ------------------------------------------------------------------------ */
/* Textos                                                                    */
/* ------------------------------------------------------------------------ */

const dois = (n: number) => String(n).padStart(2, "0");

const partesData = (iso: string) => {
  const d = new Date(iso);
  return {
    data: `${dois(d.getDate())}/${dois(d.getMonth() + 1)}/${d.getFullYear()}`,
    diaMes: `${dois(d.getDate())}/${dois(d.getMonth() + 1)}`,
    hora: `${dois(d.getHours())}:${dois(d.getMinutes())}`,
    arquivo: `${d.getFullYear()}-${dois(d.getMonth() + 1)}-${dois(d.getDate())}`,
  };
};

/** "13/10/2026, às 19:40" (horário local; o dossiê grava em UTC). */
export const registradoEm = (iso: string) => {
  const { data, hora } = partesData(iso);
  return `${data}, às ${hora}`;
};

/** "13/10/2026, 19:40" */
export const dataEHora = (iso: string) => {
  const { data, hora } = partesData(iso);
  return `${data}, ${hora}`;
};

/** "13/10 · 19:40" */
export const quandoCurto = (iso: string) => {
  const { diaMes, hora } = partesData(iso);
  return `${diaMes} · ${hora}`;
};

/** "13/10" */
export const diaMes = (iso: string) => partesData(iso).diaMes;

/** Os 8 primeiros caracteres do UUID: curto para ler, longo para não repetir. */
export const numeroConsulta = (queryId: string) => queryId.slice(0, 8);

export const nomeArquivoLaudo = (dossie: Dossie) =>
  `laudo_${numeroConsulta(dossie.query_id)}_${partesData(dossie.timestamp_iso).arquivo}.pdf`;

const plural = (n: number, um: string, varios: string) => `${n} ${n === 1 ? um : varios}`;

export const contarLeitura = (dossie: Dossie) => ({
  trechos: dossie.documentos_consultados.length,
  documentos: new Set(dossie.documentos_consultados.map((d) => d.filename)).size,
});

/** "9 trechos de 4 documentos" */
export const trechosDeDocumentos = (dossie: Dossie) => {
  const { trechos, documentos } = contarLeitura(dossie);
  return `${plural(trechos, "trecho", "trechos")} de ${plural(documentos, "documento", "documentos")}`;
};

/** "O que o sistema leu", no painel do registro sob o parecer. */
export const oQueFoiLido = (dossie: Dossie) => {
  if (dossie.destination === "TABULAR") {
    return "O cálculo sobre as planilhas carregadas; nenhum trecho de documento.";
  }
  if (contarLeitura(dossie).trechos === 0) {
    return "Nenhum trecho do acervo: a busca não encontrou o que ler.";
  }
  const planilha = dossie.destination === "HYBRID" ? " e o cálculo sobre as planilhas" : "";
  return `${trechosDeDocumentos(dossie)} do acervo${planilha}, com o texto de cada trecho guardado.`;
};

/** O detalhe da linha na lista de consultas. */
export const detalheDaConsulta = (dossie: Dossie) => {
  if (dossie.destination === "TABULAR") return "cálculo em planilha";
  if (contarLeitura(dossie).trechos === 0) return "nenhum trecho encontrado";
  return dossie.destination === "HYBRID"
    ? `${trechosDeDocumentos(dossie)} + planilha`
    : trechosDeDocumentos(dossie);
};

export const tempoDaConsulta = (dossie: Dossie) => formatarTempo(dossie.tempo_total_ms);

/** Uma linha da tabela "Documentos examinados" do laudo. */
export interface DocumentoExaminado {
  nome: string;
  paginas: string;
  trechos: number;
}

/** Os trechos agrupados por arquivo, na ordem em que entraram no contexto. */
export const documentosExaminados = (dossie: Dossie): DocumentoExaminado[] => {
  const porArquivo = new Map<string, { paginas: Set<string>; trechos: number }>();
  for (const doc of dossie.documentos_consultados) {
    const grupo = porArquivo.get(doc.filename) ?? { paginas: new Set<string>(), trechos: 0 };
    if (doc.page !== null && doc.page !== undefined && doc.page !== "") grupo.paginas.add(String(doc.page));
    grupo.trechos += 1;
    porArquivo.set(doc.filename, grupo);
  }
  return [...porArquivo.entries()].map(([nome, { paginas, trechos }]) => ({
    nome,
    paginas: [...paginas].sort((a, b) => parseInt(a) - parseInt(b)).join(", ") || "—",
    trechos,
  }));
};

const NOME_ETAPA: Record<string, string> = {
  roteando: "classificação",
  reescrevendo: "reformulação",
  buscando: "busca",
  calculando: "cálculo",
  gerando: "redação",
};

const segundos = (ms: number) =>
  (ms / 1000).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

/** "total 42,1 s · classificação 15,6 · busca 3,9 · redação 15,5" */
export const temposPorEtapa = (dossie: Dossie) =>
  [
    `total ${formatarTempo(dossie.tempo_total_ms)}`,
    ...dossie.etapas.map((e) => `${NOME_ETAPA[e.etapa] ?? e.etapa} ${segundos(e.duracao_ms)}`),
  ].join(" · ");

/* ------------------------------------------------------------------------ */
/* Verificação do acervo                                                    */
/* ------------------------------------------------------------------------ */

/**
 * O que a reexecução em `acervo_atual` encontrou.
 *  - `igual`: leu o mesmo texto e chegou ao mesmo parecer;
 *  - `acervo_mudou`: o texto entregue ao modelo mudou (`prompt_identico: false`);
 *  - `parecer_mudou`: o texto lido é o mesmo, mas o parecer saiu diferente —
 *    é o modelo, não o acervo (e na rota tabular, o agente Pandas);
 *  - `sistema_mudou`: o registro é anterior à Etapa 3 (parecer em texto livre)
 *    e foi refeito pelo sistema de hoje (parecer estruturado e conferido,
 *    `formato_identico: false`). Chamar isso de "o acervo mudou" seria falso.
 */
export type DesfechoVerificacao = "igual" | "acervo_mudou" | "parecer_mudou" | "sistema_mudou";

export const desfechoDa = (r: RelatorioDeterminismo): DesfechoVerificacao =>
  r.formato_identico === false
    ? "sistema_mudou"
    : r.prompt_identico === false
      ? "acervo_mudou"
      : r.respostas_identicas
        ? "igual"
        : "parecer_mudou";

/** "Documentos lidos", na comparação: o mesmo conjunto, ou o que entrou e saiu. */
export const mudancaNasFontes = (r: RelatorioDeterminismo, dossie: Dossie) => {
  if (dossie.destination === "TABULAR") return "Nenhum: cálculo sobre as planilhas";

  const antes = new Set(r.fontes_originais);
  const hoje = new Set(r.fontes_reexecutadas);
  const entraram = [...hoje].filter((f) => !antes.has(f));
  const sairam = [...antes].filter((f) => !hoje.has(f));

  if (entraram.length === 0 && sairam.length === 0) {
    return contarLeitura(dossie).trechos === 0
      ? "Nenhum trecho, como no registro"
      : `Os mesmos ${trechosDeDocumentos(dossie)}`;
  }
  const partes = [
    entraram.length > 0 && `entraram ${entraram.join(", ")}`,
    sairam.length > 0 && `saíram ${sairam.join(", ")}`,
  ].filter(Boolean) as string[];
  const frase = partes.join("; ");
  return frase.charAt(0).toUpperCase() + frase.slice(1);
};
