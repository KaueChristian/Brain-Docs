import { Children, isValidElement, type ReactNode } from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { cn } from "cn";
import { Separator } from "@/components/ui/separator";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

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

/**
 * Explicação sob demanda para um termo do parecer. O gatilho é um `<span>`
 * inline (ele vive dentro do texto, não é um botão) com `tabIndex`, para que a
 * explicação — a única pista do peso probatório de cada bloco — também seja
 * alcançável por teclado.
 */
const Explicacao = ({
  content,
  className,
  children,
}: {
  content: ReactNode;
  className?: string;
  children: ReactNode;
}) => (
  <Tooltip>
    <TooltipTrigger
      delay={500}
      render={
        <span
          tabIndex={0}
          className={cn(
            "cursor-help rounded-xs outline-none focus-visible:ring-2 focus-visible:ring-ring/40",
            className,
          )}
        />
      }
    >
      {children}
    </TooltipTrigger>
    <TooltipContent className="max-w-80 text-[13px] leading-snug">{content}</TooltipContent>
  </Tooltip>
);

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
            <Explicacao key={i} content={estado}>
              <span className="rounded-sm bg-primary/10 px-1.5 py-0.5 font-mono text-[0.66em] font-medium uppercase tracking-[0.1em] text-primary underline decoration-primary/40 decoration-dotted underline-offset-2">
                {parte}
              </span>
            </Explicacao>
          );
        }

        if (/^[\w\-.]+\.(pdf|txt|csv|json)$/i.test(parte) || /^p[áa]ginas?/i.test(parte)) {
          return (
            <span
              key={i}
              className="rounded-sm bg-muted px-1 py-px font-mono text-[0.78em] text-foreground [box-decoration-break:clone]"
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
    className="ml-0.5 -mb-[0.12em] inline-block h-[1em] w-[7px] rounded-[1px] bg-primary align-baseline animate-cursor"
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

/** Etiqueta de seção: rótulo mono, fio e a explicação sob o cursor. */
const EtiquetaSecao = ({ children }: { children?: ReactNode }) => {
  const { texto: rotulo, temCaret } = separarCaret(textoDe(children));
  const secao = SECOES[normalizar(rotulo)];

  const etiqueta = (
    <span
      className={cn(
        "rotulo font-medium tracking-[0.16em]",
        secao?.achado ? "text-achado" : "text-primary",
        secao && "underline decoration-dotted decoration-from-font underline-offset-4",
      )}
    >
      {rotulo}
    </span>
  );

  return (
    <h2 className="mt-6 mb-2 flex items-center gap-3 first:mt-0 animate-surgir">
      {secao?.achado && <span aria-hidden className="size-1.5 rounded-full bg-achado" />}
      {secao ? <Explicacao content={secao.explicacao}>{etiqueta}</Explicacao> : etiqueta}
      {temCaret && <Caret />}
      <Separator render={<span />} className={cn("flex-1", secao?.achado && "bg-achado/30")} />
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
  p: ({ children }) => <p className="my-3">{realcarTermos(children)}</p>,
  // O fio à esquerda marca a citação (lista não ordenada); a lista
  // numerada já tem o número como marcador e dispensa o fio. O estilo fica
  // no elemento pai porque o `li` não sabe em qual lista está.
  ul: ({ children }) => (
    <ul className="my-3 flex flex-col gap-2 [&>li]:border-l-2 [&>li]:border-border [&>li]:pl-3.5">
      {children}
    </ul>
  ),
  ol: ({ children }) => (
    <ol className="my-3 flex list-decimal flex-col gap-2 pl-6 marker:font-mono marker:text-xs marker:text-muted-foreground">
      {children}
    </ol>
  ),
  li: ({ children }) => <li>{realcarTermos(children)}</li>,
  strong: ({ children }) => <strong className="font-semibold">{realcarTermos(children)}</strong>,
  em: ({ children }) => <em className="italic">{realcarTermos(children)}</em>,
  code: ({ children }) => {
    const { texto, temCaret } = separarCaret(textoDe(children));
    return (
      <>
        <code className="rounded-sm bg-muted px-1 py-px font-mono text-[0.8em]">{texto}</code>
        {temCaret && <Caret />}
      </>
    );
  },
  blockquote: ({ children }) => (
    <blockquote className="my-3 border-l-2 border-primary/40 pl-3.5 text-foreground/80 italic">
      {children}
    </blockquote>
  ),
  // Tabela como no papel de trabalho: cabeçalho em rótulo mono sobre um fio
  // mais forte, linhas separadas por fios finos, sem moldura em volta.
  table: ({ children }) => (
    <div className="my-4 overflow-x-auto">
      <table className="w-full border-collapse text-[0.94em]">{children}</table>
    </div>
  ),
  th: ({ children }) => (
    <th className="rotulo border-b border-foreground/25 pr-4 pb-2 text-left align-bottom font-medium tracking-[0.14em] text-muted-foreground last:pr-0">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="border-b border-border/70 py-3 pr-4 align-top last:pr-0">{realcarTermos(children)}</td>
  ),
  hr: () => <hr className="my-5 border-border" />,
  a: ({ children }) => <span className="underline">{children}</span>,
};

const PLUGINS = [remarkGfm];

/**
 * O parecer em serif de leitura (Lora): é texto para ser lido com atenção, não
 * interface. Etiquetas, arquivos e páginas ficam em mono.
 */
export const AnswerMarkdown = ({ content }: { content: string }) => (
  <div className="text-base leading-[1.6] text-pretty text-foreground [&>*:first-child]:mt-0 [&>*:last-child]:mb-0">
    <Markdown remarkPlugins={PLUGINS} components={COMPONENTES}>
      {content}
    </Markdown>
  </div>
);
