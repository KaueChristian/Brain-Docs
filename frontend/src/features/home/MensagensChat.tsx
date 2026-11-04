import { useRef, useState, type ReactNode } from "react";
import { AlertTriangle, Check, Copy } from "lucide-react";
import { cn } from "cn";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter } from "@/components/ui/card";
import { Collapsible } from "@/components/ui/collapsible";
import { Separator } from "@/components/ui/separator";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useTextoSuave } from "@/hooks/useTextoSuave";
import type { AuditMessage, FonteConsultada } from "@/types/audit";
import { AnswerMarkdown, CARET_SENTINEL } from "./AnswerMarkdown";
import { TrilhaGatilho, TrilhaPainel, TrilhaViva } from "./TrilhaAuditoria";
import { RegistroParecer } from "@/features/registro/RegistroParecer";
import type { EtapaViva } from "./trilha";

/** Largura máxima das respostas e dos balões, em relação à coluna da conversa. */
const LARGURA_RESPOSTA = "max-w-[82%]";
const LARGURA_BALAO = "max-w-[62%]";

/** Quem fala vem sempre escrito, em rótulo mono, acima do que foi dito. */
const Autor = ({ className, children }: { className?: string; children: ReactNode }) => (
  <span className={cn("rotulo font-medium tracking-[0.12em]", className)}>{children}</span>
);

export const MensagemUsuario = ({ content, usuario }: { content: string; usuario: string }) => (
  <div className="flex flex-col items-end gap-2 animate-surgir">
    <Autor className="text-muted-foreground">{usuario}</Autor>
    <p
      className={cn(
        LARGURA_BALAO,
        "rounded-lg border bg-secondary px-5 py-[13px] text-base leading-[1.6] text-pretty whitespace-pre-wrap break-words",
      )}
    >
      {content}
    </p>
  </div>
);

/**
 * Cartão do parecer: papel quente com a régua verde à esquerda, que é traçada
 * de cima para baixo quando o parecer aparece. `animar` é falso quando ele só
 * está assumindo o lugar do parecer que acabou de ser escrito na mesma posição:
 * repetir a entrada apareceria como um tranco no fim do streaming.
 */
const CartaoParecer = ({
  animar = true,
  className,
  children,
}: {
  animar?: boolean;
  className?: string;
  children: ReactNode;
}) => (
  <Card className={cn("relative gap-0 py-0", className)}>
    <span
      aria-hidden
      className={cn(
        "absolute -top-px -bottom-px -left-px w-0.5 origin-top rounded-l-lg bg-primary",
        animar && "animate-regua",
      )}
    />
    {children}
  </Card>
);

const RodapeCartao = ({ children }: { children: ReactNode }) => (
  <CardFooter className="flex-col items-stretch border-t px-[22px] pt-[15px] pb-[18px]">{children}</CardFooter>
);

/** Moldura das respostas do sistema: o autor em cima, o conteúdo logo abaixo. */
const Resposta = ({
  acoes,
  animar = true,
  className,
  children,
  ...props
}: Omit<React.ComponentProps<"article">, "title"> & { acoes?: ReactNode; animar?: boolean }) => (
  <article
    className={cn("group/resposta flex flex-col gap-2", LARGURA_RESPOSTA, animar && "animate-surgir", className)}
    {...props}
  >
    <div className="relative flex h-3.5 items-center">
      <Autor className="text-primary">brain_docs_ai</Autor>
      {acoes && <div className="absolute top-1/2 right-0 -translate-y-1/2">{acoes}</div>}
    </div>
    {children}
  </article>
);

export const MensagemParecer = ({
  mensagem,
  ultima,
  semEntrada = false,
}: {
  mensagem: AuditMessage;
  ultima: boolean;
  /** Veio de uma resposta que já estava na tela: assume o lugar sem animar. */
  semEntrada?: boolean;
}) => {
  const temFontes = !!mensagem.fontes && mensagem.fontes.length > 0;
  const temTrilha = !!mensagem.trilha && mensagem.trilha.length > 0;
  const temRemovidos = !!mensagem.docsRemovidos && mensagem.docsRemovidos.length > 0;
  const painelRef = useRef<HTMLDivElement>(null);

  // A lista abre para baixo, possivelmente além da vista: ao fim da transição
  // (300ms), leva-a para dentro.
  const aoAbrirTrilha = (aberto: boolean) => {
    if (!aberto) return;
    window.setTimeout(
      () => painelRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }),
      330,
    );
  };

  return (
    <Resposta animar={!semEntrada} acoes={<AcoesParecer texto={mensagem.content} fixas={ultima} />}>
      <CartaoParecer animar={!semEntrada}>
        <CardContent className="block px-[22px] pt-[18px] pb-3.5">
          <AnswerMarkdown content={mensagem.content} />
        </CardContent>
        {temRemovidos && (
          <p
            role="note"
            className="flex items-start gap-2 border-t px-[22px] py-2.5 text-[12.5px] leading-snug text-muted-foreground"
          >
            <AlertTriangle className="mt-px size-3.5 shrink-0" />
            <span>
              Fonte removida do acervo: {mensagem.docsRemovidos!.join(", ")}. Este parecer não é mais enviado ao
              modelo como histórico.
            </span>
          </p>
        )}
        <RodapeCartao>
          {(temFontes || temTrilha) && (
            <Collapsible onOpenChange={aoAbrirTrilha}>
              <div className="flex flex-wrap items-start gap-x-4 gap-y-3">
                {temFontes && <FontesConsultadas fontes={mensagem.fontes!} removidos={mensagem.docsRemovidos} />}
                {temTrilha && <TrilhaGatilho trilha={mensagem.trilha!} compacto={temFontes} />}
              </div>
              {temTrilha && <TrilhaPainel ref={painelRef} trilha={mensagem.trilha!} />}
            </Collapsible>
          )}
          {/* Diferencial #3: o registro da consulta, o laudo e a conferência. */}
          <RegistroParecer mensagem={mensagem} separado={temFontes || temTrilha} />
        </RodapeCartao>
      </CartaoParecer>
    </Resposta>
  );
};

export const MensagemErro = ({ content }: { content: string }) => (
  <div
    role="alert"
    className="flex max-w-[82%] gap-3 rounded-lg border border-destructive/30 bg-destructive/10 px-5 py-4 animate-surgir"
  >
    <AlertTriangle className="mt-0.5 size-4 shrink-0 text-destructive" />
    <div className="min-w-0 text-[15px] leading-snug">
      <p className="font-semibold text-destructive">Não foi possível emitir o parecer</p>
      <p className="mt-1 break-words text-foreground/80">{content}</p>
    </div>
  </div>
);

/** Nota local da tela, entre fios — a mesma forma do "auditoria criada em". */
export const NotaDeSessao = ({ children }: { children: ReactNode }) => (
  <div className="rotulo flex items-center gap-4 tracking-[0.16em] text-muted-foreground/90 animate-surgir">
    <Separator className="flex-1" />
    <p>{children}</p>
    <Separator className="flex-1" />
  </div>
);

export const MensagemAviso = ({ content }: { content: string }) => (
  <NotaDeSessao>{content}</NotaDeSessao>
);

/**
 * Resposta sendo produzida. É um cartão só do começo ao fim: enquanto o modelo
 * lê o contexto ele é um tracejado com a trilha ao vivo dentro; quando o
 * primeiro pedaço do parecer chega, o mesmo elemento ganha o papel, a sombra e
 * a régua verde — o fundo e a borda mudam por transição, sem trocar de nó.
 */
export const RespostaEmConstrucao = ({
  trilha,
  texto,
}: {
  trilha: EtapaViva[];
  texto: string;
}) => {
  const visivel = useTextoSuave(texto);
  const escrevendo = !!texto;

  return (
    <Resposta aria-live="polite" aria-busy="true">
      <div
        className={cn(
          "relative rounded-lg border transition-[background-color,border-color,box-shadow] duration-500 ease-saida",
          escrevendo ? "border-border bg-card shadow-sm" : "border-dashed border-input bg-transparent",
        )}
      >
        {escrevendo && (
          <span
            aria-hidden
            className="absolute -top-px -bottom-px -left-px w-0.5 origin-top rounded-l-lg bg-primary animate-regua"
          />
        )}

        {escrevendo ? (
          <>
            <div className="px-[22px] pt-[18px] pb-3.5">
              <AnswerMarkdown content={visivel + CARET_SENTINEL} />
            </div>
            <div className="border-t px-[22px] pt-[15px] pb-[18px] animate-aparecer">
              <TrilhaViva trilha={trilha} compacta />
            </div>
          </>
        ) : (
          <div className="px-5 py-4">
            <TrilhaViva trilha={trilha} compacta={false} />
          </div>
        )}
      </div>
    </Resposta>
  );
};

/**
 * Os trechos que entraram no contexto do modelo, agrupados por arquivo. O
 * rótulo diz "consultados", não "citados": são o que o modelo leu, e a citação
 * de fato está na Relação de Evidências do próprio parecer. Por isso o selo
 * ainda não abre o PDF — a navegação por página é a Etapa 4.
 */
const FontesConsultadas = ({ fontes, removidos = [] }: { fontes: FonteConsultada[]; removidos?: string[] }) => {
  const porArquivo = new Map<string, Set<string>>();
  for (const f of fontes) {
    const paginas = porArquivo.get(f.arquivo) ?? new Set<string>();
    if (f.pagina !== null && f.pagina !== undefined && f.pagina !== "") {
      paginas.add(String(f.pagina));
    }
    porArquivo.set(f.arquivo, paginas);
  }

  const grupos = [...porArquivo.entries()];

  return (
    <div className="flex min-w-0 max-w-full items-start gap-3">
      <Tooltip>
        <TooltipTrigger
          delay={400}
          render={
            <span
              tabIndex={0}
              className="rotulo shrink-0 cursor-help rounded-sm pt-[7px] tracking-[0.16em] text-muted-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring/40"
            />
          }
        >
          Consultados
        </TooltipTrigger>
        <TooltipContent className="max-w-72">
          {fontes.length} {fontes.length === 1 ? "trecho" : "trechos"} de {grupos.length}{" "}
          {grupos.length === 1 ? "documento" : "documentos"} entraram no contexto do modelo. A citação de
          fato está na Relação de Evidências do parecer.
        </TooltipContent>
      </Tooltip>

      <ul className="flex min-w-0 flex-1 flex-wrap gap-2">
        {grupos.map(([arquivo, paginas]) => (
          <li key={arquivo} className="min-w-0 max-w-full">
            <Badge
              variant="outline"
              title={removidos.includes(arquivo) ? "Documento removido do acervo" : undefined}
              className={cn(
                "h-6 max-w-full rounded-sm border-primary/35 bg-primary/[0.05] px-2.5 font-mono text-[11.5px] font-normal text-primary",
                removidos.includes(arquivo) &&
                  "border-dashed border-muted-foreground/40 bg-transparent text-muted-foreground line-through",
              )}
            >
              <span className="truncate">{arquivo}</span>
              {paginas.size > 0 && (
                <span className="shrink-0">
                  · p. {[...paginas].sort((a, b) => parseInt(a) - parseInt(b)).join(", ")}
                </span>
              )}
            </Badge>
          </li>
        ))}
      </ul>
    </div>
  );
};

/** Ações do parecer: aparecem ao passar o cursor, e sempre no mais recente. */
const AcoesParecer = ({ texto, fixas }: { texto: string; fixas: boolean }) => {
  const [copiado, setCopiado] = useState(false);

  const copiar = async () => {
    try {
      await navigator.clipboard.writeText(texto);
      setCopiado(true);
      window.setTimeout(() => setCopiado(false), 1600);
    } catch {
      // Sem acesso à área de transferência: o botão só não confirma.
    }
  };

  return (
    <Button
      type="button"
      variant="ghost"
      size="xs"
      onClick={copiar}
      className={cn(
        "-mr-1.5 transition-opacity duration-200 group-hover/resposta:opacity-100 focus-visible:opacity-100",
        fixas ? "opacity-100" : "opacity-0",
      )}
    >
      {copiado ? <Check className="text-primary animate-surgir" /> : <Copy />}
      <span className="rotulo tracking-[0.1em]">{copiado ? "Copiado" : "Copiar parecer"}</span>
    </Button>
  );
};
