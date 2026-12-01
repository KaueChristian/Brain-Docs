import type {
  CaixaTrecho,
  DesvioVerificado,
  LocalizacaoTrecho,
  ParecerEstruturado,
} from "@/services/apiService";

/**
 * Marcações: o que liga o parecer ao documento (Etapa 4, rastreabilidade visual).
 *
 * Cada trecho que o parecer cita — como fundamento (Base Normativa) ou como
 * achado (Desvios Materiais) — vira uma marcação: o arquivo, a página e as
 * faixas que o backend calculou ao conferir o trecho contra o documento
 * (`verificacao.coordenadas`, PRM-3). O leitor desenha as faixas sobre a página,
 * e a conversa transforma o selo "trecho conferido no documento" no atalho que
 * leva até elas.
 *
 * Nada aqui decide ONDE um trecho está: isso é do backend, que confere contra o
 * texto que o modelo leu. A tela só mostra o que veio no parecer — por isso um
 * trecho não localizado abre a página que o modelo indicou sem destaque nenhum,
 * dizendo que ela não foi conferida, em vez de marcar um lugar aproximado.
 */

/** `varredura`: as ocorrências da varredura completa (diferencial #1), que não são fundamento nem achado. */
export type SecaoMarcacao = "base" | "desvio" | "varredura";

export type TipoMarcacao = "BASE_NORMATIVA" | "OCORRENCIA" | DesvioVerificado["tipo"];

export interface Marcacao {
  /** Único entre os pareceres da conversa: `<parecer>:<seção>:<posição>`. */
  id: string;
  secao: SecaoMarcacao;
  /** Posição do item na seção do parecer; é o que o liga à linha do markdown. */
  indice: number;
  tipo: TipoMarcacao;
  arquivo: string;
  /** Página onde o trecho começa: a conferida ou, sem conferência, a que o modelo indicou. */
  pagina: number | null;
  /** Uma faixa por linha do trecho, em fração da página. Vazio: não há o que destacar. */
  caixas: CaixaTrecho[];
  situacao: LocalizacaoTrecho["situacao"];
  /** A página que o modelo declarou (difere de `pagina` quando a referência foi corrigida). */
  paginaDeclarada: number | null;
  /** Por que o trecho importa: o fundamento que ele dá ao parecer, ou a descrição do desvio. */
  motivo: string;
}

export const ROTULO_MARCACAO: Record<TipoMarcacao, string> = {
  BASE_NORMATIVA: "Base normativa",
  OCORRENCIA: "Ocorrência da varredura",
  NAO_CONFORMIDADE: "Não conformidade",
  LACUNA: "Lacuna",
  CITACAO_INEXISTENTE: "Citação inexistente",
  NORMA_FORA_DE_VIGENCIA: "Norma fora de vigência",
  NORMA_CITADA_AUSENTE: "Norma citada fora do acervo",
  EXIGENCIA_NAO_EVIDENCIADA: "Exigência não evidenciada",
  DIVERGENCIA_RECONCILIACAO: "Divergência na reconciliação",
  SECAO_AUSENTE: "Seção do modelo ausente",
  SECAO_DIVERGENTE: "Seção divergente do modelo",
};

/** Achado de auditoria (âmbar), e não fundamento do parecer (verde). */
export const ehDesvio = (m: Marcacao) => m.secao === "desvio";

/** O sistema achou o trecho e sabe onde ele fica na página. */
export const temDestaque = (m: Marcacao) => m.caixas.length > 0;

/** O leitor só abre PDF: os demais tipos não têm página nem coordenada. */
export const ehPdf = (arquivo: string) => /\.pdf$/i.test(arquivo.trim());

/** Identifica o parecer de uma mensagem da conversa (a mesma chave do React). */
export const chaveDoParecer = (auditId: string, indiceDaMensagem: number) => `${auditId}-${indiceDaMensagem}`;

/** A marcação pertence ao parecer `chave`? */
export const eDoParecer = (id: string | undefined, chave: string) => !!id && id.startsWith(`${chave}:`);

/**
 * As marcações de um parecer, na ordem em que ele as cita.
 *
 * Ficam de fora: o que não é PDF (planilha, TXT, o resultado do cálculo), o que
 * cita documento já removido do acervo e o desvio sem trecho — uma lacuna é a
 * AUSÊNCIA de algo no documento, não há lugar para apontar.
 */
export const marcacoesDoParecer = (
  parecer: ParecerEstruturado | undefined,
  chave: string,
  removidos: string[] = [],
): Marcacao[] => {
  if (!parecer) return [];

  const abrivel = (arquivo: string | null | undefined): arquivo is string =>
    !!arquivo && ehPdf(arquivo) && !removidos.includes(arquivo);

  const marcacoes: Marcacao[] = [];

  parecer.base_normativa.forEach((e, indice) => {
    if (!abrivel(e.arquivo) || e.verificacao.situacao === "sem_trecho") return;
    marcacoes.push({
      id: `${chave}:base:${indice}`,
      secao: "base",
      indice,
      tipo: "BASE_NORMATIVA",
      arquivo: e.arquivo,
      pagina: e.pagina ?? null,
      caixas: e.verificacao.coordenadas ?? [],
      situacao: e.verificacao.situacao,
      paginaDeclarada: e.verificacao.pagina_declarada ?? null,
      motivo: e.fundamento,
    });
  });

  parecer.desvios_materiais.forEach((d, indice) => {
    if (!abrivel(d.arquivo) || d.verificacao.situacao === "sem_trecho") return;
    marcacoes.push({
      id: `${chave}:desvio:${indice}`,
      secao: "desvio",
      indice,
      tipo: d.tipo,
      arquivo: d.arquivo,
      pagina: d.pagina ?? null,
      caixas: d.verificacao.coordenadas ?? [],
      situacao: d.verificacao.situacao,
      paginaDeclarada: d.verificacao.pagina_declarada ?? null,
      motivo: d.descricao,
    });
  });

  // Diferencial #1: cada ocorrência da varredura completa também se confere no PDF.
  (parecer.analise?.ocorrencias ?? []).forEach((o, indice) => {
    if (!abrivel(o.arquivo) || o.verificacao.situacao === "sem_trecho") return;
    marcacoes.push({
      id: `${chave}:varredura:${indice}`,
      secao: "varredura",
      indice,
      tipo: "OCORRENCIA",
      arquivo: o.arquivo,
      pagina: o.pagina ?? null,
      caixas: o.verificacao.coordenadas ?? [],
      situacao: o.verificacao.situacao,
      paginaDeclarada: null,
      motivo: o.termos.length ? `Menciona ${o.termos.join(", ")} (${o.rotulo}).` : o.rotulo,
    });
  });

  return marcacoes;
};

/** A primeira marcação que o leitor consegue destacar (a que abre sozinha ao responder). */
export const primeiraComDestaque = (marcacoes: Marcacao[]) => marcacoes.find(temDestaque);

/** Onde o trecho começa: a primeira faixa, na primeira página que ele ocupa. */
export const inicioDaMarcacao = (m: Marcacao): CaixaTrecho | undefined =>
  m.caixas.reduce<CaixaTrecho | undefined>(
    (primeira, c) =>
      !primeira || c.pagina < primeira.pagina || (c.pagina === primeira.pagina && c.y0 < primeira.y0)
        ? c
        : primeira,
    undefined,
  );

/** As faixas de um arquivo, por página — o que cada página do leitor desenha. */
export const faixasPorPagina = (marcacoes: Marcacao[], arquivo: string) => {
  const porPagina = new Map<number, { marcacao: Marcacao; caixas: CaixaTrecho[] }[]>();
  for (const marcacao of marcacoes) {
    if (marcacao.arquivo !== arquivo) continue;
    const dela = new Map<number, CaixaTrecho[]>();
    for (const caixa of marcacao.caixas) {
      dela.set(caixa.pagina, [...(dela.get(caixa.pagina) ?? []), caixa]);
    }
    for (const [pagina, caixas] of dela) {
      porPagina.set(pagina, [...(porPagina.get(pagina) ?? []), { marcacao, caixas }]);
    }
  }
  return porPagina;
};

const SECOES_COM_CITACAO: Record<string, SecaoMarcacao> = {
  "base normativa": "base",
  "desvios materiais": "desvio",
  "varredura completa": "varredura",
};

/**
 * Em que linha do markdown do parecer está cada marcação.
 *
 * O markdown é montado pelo backend a partir do mesmo parecer estruturado
 * (`renderizar_markdown` em `ai_engine/parecer.py`): uma linha `- ...` por item,
 * na ordem, sob "Base Normativa" e "Desvios Materiais". É essa correspondência
 * que permite pôr o atalho no próprio item citado.
 *
 * Fecha na dúvida: se a seção não tiver exatamente um item por elemento do
 * parecer, ou se a linha não citar o arquivo da marcação, ela fica sem atalho.
 * Um atalho no item errado levaria o auditor a conferir o trecho de outra
 * citação — pior do que não ter atalho.
 */
export const marcacoesPorLinha = (
  markdown: string,
  parecer: ParecerEstruturado | undefined,
  marcacoes: Marcacao[],
): Map<number, Marcacao> => {
  const porLinha = new Map<number, Marcacao>();
  if (!parecer || marcacoes.length === 0) return porLinha;

  const linhas = markdown.split("\n");
  const itens: Record<SecaoMarcacao, number[]> = { base: [], desvio: [], varredura: [] };
  let secao: SecaoMarcacao | undefined;

  linhas.forEach((linha, i) => {
    const titulo = /^#{1,6}\s+(.+?)\s*$/.exec(linha);
    if (titulo) {
      secao = SECOES_COM_CITACAO[titulo[1].toLowerCase()];
    } else if (secao && linha.startsWith("- ")) {
      itens[secao].push(i);
    }
  });

  const esperados: Record<SecaoMarcacao, number> = {
    base: parecer.base_normativa.length,
    desvio: parecer.desvios_materiais.length,
    varredura: parecer.analise?.ocorrencias?.length ?? 0,
  };

  for (const marcacao of marcacoes) {
    const daSecao = itens[marcacao.secao];
    if (daSecao.length !== esperados[marcacao.secao]) continue;
    const i = daSecao[marcacao.indice];
    if (i === undefined || !linhas[i].includes(marcacao.arquivo)) continue;
    // As posições do react-markdown contam as linhas a partir de 1.
    porLinha.set(i + 1, marcacao);
  }

  return porLinha;
};
