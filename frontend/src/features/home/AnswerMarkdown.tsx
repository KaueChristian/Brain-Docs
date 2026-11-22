import {
  Children,
  createContext,
  isValidElement,
  memo,
  useContext,
  useEffect,
  useRef,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { ArrowUpRight } from "lucide-react";
import { cn } from "cn";
import { Separator } from "@/components/ui/separator";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { temDestaque, type Marcacao } from "@/features/visualizador/marcacoes";

/**
 * O parecer chega em markdown, com as 4 seções que o prompt fiduciário exige
 * (ai_engine/prompts.py). Aqui elas não viram títulos genéricos: viram
 * etiquetas de papel de trabalho, cada uma explicando, ao passar o cursor, o
 * peso probatório do bloco — se é o que está escrito no documento, o que o
 * modelo deduziu, ou o que ele não pôde sustentar.
 */

/** Marcador que a bolha de streaming injeta para posicionar o cursor no texto. */
export const CARET_SENTINEL = "⁣caret⁣";

/**
 * O que liga os itens citados do parecer ao leitor de documentos (Etapa 4).
 * Com isto, o selo "trecho conferido no documento" de cada item vira o atalho
 * que abre o PDF na página, com o trecho destacado.
 */
export interface Citacoes {
  /** A marcação de cada item citado, pela linha dele no markdown. */
  porLinha: Map<number, Marcacao>;
  /** A marcação em foco no leitor, se for deste parecer. */
  ativa?: string;
  /** Muda quando a conversa deve trazer para a vista o item da marcação em foco. */
  rolarNoPedido?: number;
  abrir: (marcacao: Marcacao) => void;
}

const CitacoesContext = createContext<Citacoes | undefined>(undefined);

/** A marcação do item de lista em que o texto está (para o selo saber o que abrir). */
const MarcacaoDoItem = createContext<Marcacao | undefined>(undefined);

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
  // Diferenciais #1, #4 e #5: seções montadas pelo sistema, não pelo modelo.
  "varredura completa": {
    explicacao:
      "O sistema leu todos os dispositivos dos documentos da auditoria, um por um, e lista cada um que menciona o tema, sem o corte da busca comum. A varredura é por palavra (com variação de gênero, número e sufixo): sinônimo que a pergunta não traz não é procurado.",
  },
  "exigências verificadas": {
    explicacao:
      "Cada frase de obrigação do documento de referência, levantada pelo sistema, e se o documento examinado mostra que ela foi cumprida. “Evidenciada” só vale com trecho achado no examinado; sem ele, a exigência fica como não evidenciada.",
    achado: true,
  },
  "reconciliação em lote": {
    explicacao:
      "As regras tiradas do texto do documento (valor global, parcelas, vigência) aplicadas pelo sistema a todas as linhas da planilha. O cálculo é do código, não do modelo.",
    achado: true,
  },
  "comparação com o documento-modelo": {
    explicacao:
      "As seções do documento pareadas com as do modelo pelo título: as que faltam, as que sobram, as que estão fora de ordem e os números do modelo que o documento não traz.",
    achado: true,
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

/**
 * Etapa 3 (PRM-3): o que o backend apurou sobre cada trecho citado, ao conferi-lo
 * contra os documentos que o modelo leu. `achado`: merece a atenção do auditor.
 */
const VERIFICACOES: Record<string, { explicacao: string; achado?: boolean }> = {
  "trecho conferido no documento": {
    explicacao:
      "O sistema achou este trecho, palavra por palavra, no documento e na página indicados. O texto mostrado é o do documento, não a cópia do modelo.",
  },
  "trecho conferido no documento; referência corrigida": {
    explicacao:
      "O trecho existe no documento, mas em outra página (ou outro arquivo) do que o modelo indicou. A referência mostrada já é a verdadeira.",
  },
  "trecho não localizado no documento": {
    explicacao:
      "O sistema não achou este trecho em nenhum documento que o modelo leu nesta consulta. Pode ser paráfrase ou invenção: confira na fonte antes de usar.",
    achado: true,
  },
  "trecho não localizado; conferir": {
    explicacao: "Nenhum trecho deste local foi achado literalmente nos documentos lidos. Confira na fonte.",
    achado: true,
  },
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

/**
 * O selo do que o backend apurou sobre um trecho citado. Num item que tem
 * marcação (Etapa 4) ele é também o atalho: abre o documento na página, com o
 * trecho destacado — é o "verificável em um clique" da rastreabilidade visual.
 * É um `<span>` com papel de botão, e não um `<button>`: o selo é texto corrido
 * e precisa quebrar de linha junto com ele na coluna estreita.
 */
const SeloVerificacao = ({ texto, explicacao, achado }: { texto: string; explicacao: string; achado?: boolean }) => {
  const citacoes = useContext(CitacoesContext);
  const marcacao = useContext(MarcacaoDoItem);

  const forma = cn(
    "rounded-sm px-1 py-px font-mono text-[0.7em] tracking-[0.04em] underline underline-offset-2 [box-decoration-break:clone]",
    achado ? "bg-achado/10 text-achado decoration-achado/50" : "bg-primary/[0.07] text-primary decoration-primary/40",
  );

  if (!citacoes || !marcacao) {
    return (
      <Explicacao content={explicacao}>
        <span className={cn(forma, "decoration-dotted")}>{texto}</span>
      </Explicacao>
    );
  }

  const emFoco = citacoes.ativa === marcacao.id;
  const abrir = () => citacoes.abrir(marcacao);
  const aoTeclar = (e: KeyboardEvent) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      abrir();
    }
  };

  return (
    <Tooltip>
      <TooltipTrigger
        delay={500}
        render={
          <span
            role="button"
            tabIndex={0}
            aria-pressed={emFoco}
            data-atalho-citacao={marcacao.id}
            onClick={abrir}
            onKeyDown={aoTeclar}
            className={cn(
              forma,
              "cursor-pointer outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring/40",
              achado ? "hover:bg-achado/20" : "hover:bg-primary/15",
              emFoco && (achado ? "bg-achado/25" : "bg-primary/20"),
            )}
          />
        }
      >
        {texto}
        <ArrowUpRight aria-hidden className="ml-0.5 inline size-[1.1em] -translate-y-px" />
      </TooltipTrigger>
      <TooltipContent className="max-w-80 text-[13px] leading-snug">
        {explicacao}{" "}
        {temDestaque(marcacao)
          ? "Clique para ver o trecho destacado no documento."
          : marcacao.pagina
            ? "Clique para abrir a página que o modelo indicou."
            : "Clique para abrir o documento."}
      </TooltipContent>
    </Tooltip>
  );
};

/**
 * Item de lista do parecer. Quando o item é uma citação com marcação, ele a
 * entrega ao selo (que vira atalho) e se mostra em foco enquanto o leitor está
 * naquele trecho — a régua à esquerda pega a cor da marca. Se o foco veio de
 * fora da conversa (as setas do leitor) ou de um clique que abriu o leitor e
 * estreitou a coluna, o item volta para a vista depois que o painel assenta.
 */
const ItemDeLista = ({ linha, children }: { linha?: number; children?: ReactNode }) => {
  const citacoes = useContext(CitacoesContext);
  const marcacao = linha === undefined ? undefined : citacoes?.porLinha.get(linha);
  const emFoco = !!marcacao && citacoes?.ativa === marcacao.id;
  const rolarNoPedido = emFoco ? citacoes?.rolarNoPedido : undefined;
  const ref = useRef<HTMLLIElement>(null);

  useEffect(() => {
    if (rolarNoPedido === undefined) return;
    const espera = window.setTimeout(
      () => ref.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }),
      340,
    );
    return () => window.clearTimeout(espera);
  }, [rolarNoPedido]);

  return (
    <li ref={ref} data-citacao={marcacao?.secao} data-em-foco={emFoco || undefined}>
      <MarcacaoDoItem.Provider value={marcacao}>{realcarTermos(children)}</MarcacaoDoItem.Provider>
    </li>
  );
};

const RE_REALCE = new RegExp(
  `(${CARET_SENTINEL})` +
    "|(EVID[ÊE]NCIA DIRETA|APROXIMA[ÇC][ÃA]O FUNDAMENTADA|ABSTEN[ÇC][ÃA]O)" +
    "|(trecho conferido no documento; referência corrigida|trecho conferido no documento" +
    "|trecho não localizado no documento|trecho não localizado; conferir)" +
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

        const verificacao = VERIFICACOES[parte.trim().toLowerCase()];
        if (verificacao) {
          return <SeloVerificacao key={i} texto={parte} explicacao={verificacao.explicacao} achado={verificacao.achado} />;
        }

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
    <ul
      className={cn(
        "my-3 flex flex-col gap-2 [&>li]:border-l-2 [&>li]:border-border [&>li]:pl-3.5",
        // A citação que o leitor de documentos está mostrando: a régua pega a cor da marca.
        "[&>li]:transition-[border-color] [&>li]:duration-300 [&>li[data-em-foco]]:border-primary",
        "[&>li[data-em-foco][data-citacao=desvio]]:border-achado",
      )}
    >
      {children}
    </ul>
  ),
  ol: ({ children }) => (
    <ol className="my-3 flex list-decimal flex-col gap-2 pl-6 marker:font-mono marker:text-xs marker:text-muted-foreground">
      {children}
    </ol>
  ),
  li: ({ children, node }) => <ItemDeLista linha={node?.position?.start.line}>{children}</ItemDeLista>,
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
 *
 * `citacoes` (só no parecer final e conferido) liga os itens citados ao leitor
 * de documentos. Vai por contexto, e não por `components`, porque o mapa de
 * componentes precisa ser o mesmo objeto em todo render (ver `COMPONENTES`).
 *
 * `memo`: abrir ou trocar o trecho no leitor renderiza a conversa de novo, e o
 * `react-markdown` analisaria o texto de TODOS os pareceres a cada clique. Com
 * `citacoes` memorizado por parecer, só o que mudou de foco é refeito.
 */
export const AnswerMarkdown = memo(function AnswerMarkdown({
  content,
  citacoes,
}: {
  content: string;
  citacoes?: Citacoes;
}) {
  return (
    <div className="text-base leading-[1.6] text-pretty text-foreground [&>*:first-child]:mt-0 [&>*:last-child]:mb-0">
      <CitacoesContext.Provider value={citacoes}>
        <Markdown remarkPlugins={PLUGINS} components={COMPONENTES}>
          {content}
        </Markdown>
      </CitacoesContext.Provider>
    </div>
  );
});
