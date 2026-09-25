import { Children, isValidElement, type ReactNode } from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { Tooltip } from "@/components/ui/tooltip";

/**
 * O parecer chega em markdown, com as 4 seções que o prompt fiduciário exige
 * (ai_engine/prompts.py). Aqui elas não viram títulos genéricos: viram
 * etiquetas de papel de trabalho, cada uma explicando, ao passar o cursor, o
 * peso probatório do bloco — se é o que está escrito no documento, o que o
 * modelo deduziu, ou o que ele não pôde sustentar.
 */

/** Marcador que a bolha de streaming injeta para posicionar o cursor no texto. */
export const CARET_SENTINEL = "⁣caret⁣";

interface Secao {
  explicacao: string;
  achado?: boolean;
}

const SECOES: Record<string, Secao> = {
  parecer: {
    explicacao:
      "A conclusão do sistema sobre a sua pergunta. Vale até onde os trechos citados abaixo sustentam — confira a Base Normativa antes de usar.",
  },
  "base normativa": {
    explicacao:
      "Os trechos dos documentos indexados que fundamentam o parecer, com arquivo e página. É o que o modelo leu, não o que ele sabe de fora do acervo.",
  },
  "desvios materiais": {
    explicacao:
      "As divergências entre a regra e o dado, e as lacunas encontradas. Inclui norma citada na pergunta que não existe no acervo.",
    achado: true,
  },
  "relação de evidências": {
    explicacao:
      "Cada trecho usado na resposta, por arquivo e página, para você conferir na fonte.",
  },
};

/** Os 3 estados de evidência que o prompt obriga o modelo a declarar. */
const ESTADOS: Record<string, string> = {
  "evidência direta":
    "A informação está escrita no documento recuperado. É citação, não interpretação.",
  "aproximação fundamentada":
    "Dedução construída a partir dos trechos recuperados. Não é citação direta — a resposta aponta a lacuna que a torna imprecisa.",
  abstenção:
    "Nenhum trecho do acervo sustenta uma resposta. O sistema se recusa a responder em vez de inventar.",
};

const normalizar = (texto: string) => texto.trim().toLowerCase().replace(/[:.]$/, "");

const RE_REALCE = new RegExp(
  `(${CARET_SENTINEL})` +
    "|(EVID[ÊE]NCIA DIRETA|APROXIMA[ÇC][ÃA]O FUNDAMENTADA|ABSTEN[ÇC][ÃA]O)" +
    "|([\\w\\-.]+\\.(?:pdf|txt|csv|json))" +
    "|(P[áa]ginas?:?\\s*\\d+(?:\\s*[-–]\\s*\\d+)?)",
  "gi",
);

/**
 * Realça, dentro do texto corrido: os 3 estados de evidência (com explicação),
 * os nomes de arquivo e as páginas citadas. Arquivo e página em monoespaçada
 * porque são referências a conferir, não prosa.
 */
const realcarTermos = (node: ReactNode): ReactNode =>
  Children.map(node, (filho) => {
    if (typeof filho === "string") {
      const partes = filho.split(RE_REALCE).filter((p) => p !== undefined && p !== "");
      return partes.map((parte, i) => {
        if (parte === CARET_SENTINEL) return <Caret key={i} />;

        const estado = ESTADOS[normalizar(parte)];
        if (estado) {
          return (
            <Tooltip key={i} content={estado}>
              <span className="font-mono text-[0.7em] font-medium uppercase tracking-wide text-theme bg-theme-soft rounded-[4px] px-1.5 py-0.5 underline decoration-dotted decoration-theme/40 underline-offset-2">
                {parte}
              </span>
            </Tooltip>
          );
        }

        if (/^[\w\-.]+\.(pdf|txt|csv|json)$/i.test(parte) || /^p[áa]ginas?/i.test(parte)) {
          return (
            <span
              key={i}
              className="font-mono text-[0.8em] text-tinta bg-razao rounded-[4px] px-1 py-px [box-decoration-break:clone]"
            >
              {parte}
            </span>
          );
        }
        return parte;
      });
    }
    if (isValidElement<{ children?: ReactNode }>(filho) && filho.props.children) {
      return { ...filho, props: { ...filho.props, children: realcarTermos(filho.props.children) } };
    }
    return filho;
  });

const Caret = () => (
  <span
    aria-hidden
    className="inline-block w-[7px] h-[1em] ml-0.5 -mb-[0.12em] rounded-[1px] bg-theme align-baseline animate-cursor"
  />
);

/**
 * Durante o streaming o sentinela do cursor pode cair dentro de um título ou
 * de um trecho de código, onde o texto não passa por `realcarTermos` — e
 * aparecia na tela como a palavra "caret" (ex.: "DESVCARET").
 */
const separarCaret = (texto: string) => ({
  texto: texto.replace(CARET_SENTINEL, ""),
  temCaret: texto.includes(CARET_SENTINEL),
});

const textoDe = (children: ReactNode): string =>
  Children.toArray(children)
    .map((c) =>
      typeof c === "string"
        ? c
        : isValidElement<{ children?: ReactNode }>(c)
          ? textoDe(c.props.children)
          : "",
    )
    .join("");

/** Etiqueta de seção: fio, rótulo em versalete e a explicação sob o cursor. */
const EtiquetaSecao = ({ children }: { children?: ReactNode }) => {
  const { texto: rotulo, temCaret } = separarCaret(textoDe(children));
  const secao = SECOES[normalizar(rotulo)];

  const etiqueta = (
    <span
      className={`font-mono text-[0.68rem] font-medium uppercase tracking-[0.14em] ${
        secao?.achado ? "text-achado" : "text-theme"
      } ${secao ? "underline decoration-dotted decoration-from-font underline-offset-4" : ""}`}
    >
      {rotulo}
    </span>
  );

  return (
    <h2 className="flex items-center gap-2.5 mt-6 mb-2 first:mt-0 font-sans animate-surgir">
      {secao?.achado && (
        <span aria-hidden className="size-1.5 rounded-full bg-achado" />
      )}
      {secao ? <Tooltip content={secao.explicacao}>{etiqueta}</Tooltip> : etiqueta}
      {temCaret && <Caret />}
      <span
        className={`flex-1 h-px ${secao?.achado ? "bg-achado/30" : "bg-fio"}`}
        aria-hidden
      />
    </h2>
  );
};

/**
 * Fora do componente de propósito: definidos inline, cada render criava
 * funções novas e o React remontava todos os parágrafos a cada pedaço do
 * streaming.
 */
const COMPONENTES: Components = {
  h1: EtiquetaSecao,
  h2: EtiquetaSecao,
  h3: EtiquetaSecao,
  p: ({ children }) => <p className="my-2">{realcarTermos(children)}</p>,
  // O fio à esquerda marca a citação (lista não ordenada); a lista
  // numerada já tem o número como marcador e dispensa o fio. O estilo fica
  // no elemento pai porque o `li` não sabe em qual lista está.
  ul: ({ children }) => (
    <ul className="my-2 flex flex-col gap-1.5 [&>li]:pl-3.5 [&>li]:border-l-2 [&>li]:border-fio">
      {children}
    </ul>
  ),
  ol: ({ children }) => (
    <ol className="my-2 flex flex-col gap-1.5 list-decimal pl-6 marker:font-mono marker:text-xs marker:text-grafite">
      {children}
    </ol>
  ),
  li: ({ children }) => <li>{realcarTermos(children)}</li>,
  strong: ({ children }) => (
    <strong className="font-semibold">{realcarTermos(children)}</strong>
  ),
  em: ({ children }) => <em className="italic">{realcarTermos(children)}</em>,
  code: ({ children }) => {
    const { texto, temCaret } = separarCaret(textoDe(children));
    return (
      <>
        <code className="font-mono text-[0.8em] bg-razao rounded-[4px] px-1 py-px">
          {texto}
        </code>
        {temCaret && <Caret />}
      </>
    );
  },
  blockquote: ({ children }) => (
    <blockquote className="border-l-2 border-theme/40 pl-3.5 my-2.5 text-tinta/80 italic">
      {children}
    </blockquote>
  ),
  table: ({ children }) => (
    <div className="my-3 overflow-x-auto rounded-lg border border-fio">
      <table className="w-full font-sans text-[0.82rem] border-collapse">{children}</table>
    </div>
  ),
  th: ({ children }) => (
    <th className="border-b border-fio px-2.5 py-1.5 bg-razao text-left font-mono text-[0.68rem] font-medium uppercase tracking-wide">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="border-b border-fio/70 px-2.5 py-1.5 align-top">
      {realcarTermos(children)}
    </td>
  ),
  hr: () => <hr className="my-4 border-fio" />,
  a: ({ children }) => <span className="underline">{children}</span>,
};

const PLUGINS = [remarkGfm];

/**
 * O parecer em serif de leitura (Newsreader): é texto para ser lido com
 * atenção, não interface. Etiquetas, arquivos e páginas ficam em mono.
 */
export const AnswerMarkdown = ({ content }: { content: string }) => (
  <div className="font-serif text-[16.5px] leading-[1.7] text-tinta [font-optical-sizing:auto]">
    <Markdown remarkPlugins={PLUGINS} components={COMPONENTES}>
      {content}
    </Markdown>
  </div>
);
