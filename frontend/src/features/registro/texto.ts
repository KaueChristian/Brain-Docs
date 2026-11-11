/*
 * O texto do parecer visto pelo registro: as seções que o prompt fiduciário
 * exige (`## Parecer`, `## Base Normativa`, `## Desvios Materiais`, `## Relação
 * de Evidências`, ver backend/ai_engine/prompts.py) e a comparação palavra a
 * palavra entre o parecer registrado e o refeito.
 */

const normalizarTitulo = (linha: string) =>
  linha
    .replace(/^#{1,6}\s*/, "")
    .replace(/[*`]/g, "")
    .replace(/[:.]\s*$/, "")
    .trim()
    .toLowerCase();

/**
 * O parecer separado por seção (título em minúsculas → corpo em markdown), ou
 * `null` quando ele não veio nas seções (resposta do agente Pandas, abstenção).
 */
export const separarSecoes = (markdown: string): Map<string, string> | null => {
  const secoes = new Map<string, string>();
  let atual: string | null = null;
  let corpo: string[] = [];

  const fechar = () => {
    if (atual !== null) secoes.set(atual, corpo.join("\n").trim());
  };

  for (const linha of markdown.split(/\r?\n/)) {
    if (/^#{1,6}\s+\S/.test(linha)) {
      fechar();
      atual = normalizarTitulo(linha);
      corpo = [];
    } else if (atual !== null) {
      corpo.push(linha);
    }
  }
  fechar();

  return secoes.size > 0 ? secoes : null;
};

/** Markdown reduzido a texto corrido, para comparar e mostrar lado a lado. */
export const textoCorrido = (markdown: string) =>
  markdown
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/^\s*(?:[-*+]|\d+\.)\s+/gm, "")
    .replace(/^\s*>\s?/gm, "")
    // Só `*` e crase: `_` é parte de nome de arquivo (CONTRATO_045_2024.pdf).
    .replace(/[*`]/g, "")
    .replace(/\s+/g, " ")
    .trim();

const TITULOS: Record<string, string> = {
  parecer: "Parecer",
  "base normativa": "Base Normativa",
  "desvios materiais": "Desvios Materiais",
  "relação de evidências": "Relação de Evidências",
};

const tituloDaSecao = (chave: string) => TITULOS[chave] ?? chave.charAt(0).toUpperCase() + chave.slice(1);

export interface SecaoComparada {
  /** Ausente quando o parecer não veio em seções e a comparação é do texto todo. */
  titulo?: string;
  antes: Pedaco[];
  depois: Pedaco[];
}

/**
 * Onde o parecer refeito difere do registrado: só as seções que mudaram, cada
 * uma comparada palavra a palavra. `soFormatacao`: os textos diferem apenas em
 * espaços e quebras de linha (o backend compara byte a byte).
 */
export const compararPareceres = (
  registrado: string,
  refeito: string,
): { secoes: SecaoComparada[]; soFormatacao: boolean } => {
  const antes = separarSecoes(registrado);
  const depois = separarSecoes(refeito);

  if (antes && depois) {
    const nomes = [...new Set([...antes.keys(), ...depois.keys()])];
    const secoes = nomes
      .map((nome) => ({ nome, a: textoCorrido(antes.get(nome) ?? ""), b: textoCorrido(depois.get(nome) ?? "") }))
      .filter(({ a, b }) => a !== b)
      .map(({ nome, a, b }) => ({ titulo: tituloDaSecao(nome), ...compararPalavras(a, b) }));
    return { secoes, soFormatacao: secoes.length === 0 };
  }

  const a = textoCorrido(registrado);
  const b = textoCorrido(refeito);
  return a === b ? { secoes: [], soFormatacao: true } : { secoes: [compararPalavras(a, b)], soFormatacao: false };
};

export interface Pedaco {
  texto: string;
  /** Não está no outro texto: é o que mudou. */
  diferente: boolean;
}

// Acima disto a tabela da comparação pesaria na tela (o parecer da seção
// "Parecer" tem dezenas de palavras; isto cobre ~700 × 700).
const LIMITE_CELULAS = 500_000;

/**
 * Compara dois textos palavra a palavra (maior subsequência comum) e marca, em
 * cada um, as palavras que o outro não tem. Palavras vizinhas com a mesma marca
 * saem juntas, para o realce ficar em faixas, não em palavras soltas.
 */
export const compararPalavras = (a: string, b: string): { antes: Pedaco[]; depois: Pedaco[] } => {
  const pa = a.split(/\s+/).filter(Boolean);
  const pb = b.split(/\s+/).filter(Boolean);
  const n = pa.length;
  const m = pb.length;

  const juntar = (palavras: string[], comum: boolean[]): Pedaco[] => {
    const pedacos: Pedaco[] = [];
    palavras.forEach((p, i) => {
      const diferente = !comum[i];
      const ultimo = pedacos[pedacos.length - 1];
      if (ultimo && ultimo.diferente === diferente) ultimo.texto += ` ${p}`;
      else pedacos.push({ texto: p, diferente });
    });
    return pedacos;
  };

  if (n * m > LIMITE_CELULAS) {
    return { antes: [{ texto: a, diferente: false }], depois: [{ texto: b, diferente: false }] };
  }

  // lcs[i][j] = maior subsequência comum entre pa[i..] e pb[j..]
  const largura = m + 1;
  const lcs = new Uint32Array((n + 1) * largura);
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      lcs[i * largura + j] =
        pa[i] === pb[j]
          ? lcs[(i + 1) * largura + j + 1] + 1
          : Math.max(lcs[(i + 1) * largura + j], lcs[i * largura + j + 1]);
    }
  }

  const comumA = new Array<boolean>(n).fill(false);
  const comumB = new Array<boolean>(m).fill(false);
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (pa[i] === pb[j]) {
      comumA[i++] = true;
      comumB[j++] = true;
    } else if (lcs[(i + 1) * largura + j] >= lcs[i * largura + j + 1]) {
      i++;
    } else {
      j++;
    }
  }

  return { antes: juntar(pa, comumA), depois: juntar(pb, comumB) };
};
