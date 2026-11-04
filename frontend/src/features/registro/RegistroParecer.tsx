import { useRef, useState, type ReactNode } from "react";
import { AlertTriangle, ChevronDown, FileText } from "lucide-react";
import { cn } from "cn";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { Tickmark } from "@/features/home/TrilhaAuditoria";
import type { AuditMessage } from "@/types/audit";
import { IconeSelo, Selo } from "./Selo";
import { classeSeloBotao, type TomSelo } from "./tomSelo";
import { LaudoDialog } from "./LaudoDialog";
import {
  numeroConsulta,
  oQueFoiLido,
  registradoEm,
  situacaoDoParecer,
  useRegistro,
  type EstadoRegistro,
} from "./registro";

/**
 * A linha "Registro" no rodapé do parecer: o selo diz se a consulta ficou
 * registrada e se o registro ainda confere; abre o que foi registrado e o laudo.
 * `separado`: há fontes ou trilha acima, então ela ganha o fio tracejado.
 */
export const RegistroParecer = ({ mensagem, separado }: { mensagem: AuditMessage; separado: boolean }) => {
  const situacao = situacaoDoParecer(mensagem);
  const moldura = cn("flex flex-col", separado && "mt-3.5 border-t border-dashed pt-3");

  if (situacao.tipo === "registrado") {
    return <Registrado key={situacao.queryId} queryId={situacao.queryId} className={moldura} />;
  }

  return (
    <div className={moldura}>
      <LinhaRegistro>
        {situacao.tipo === "falhou" ? (
          <SeloExplicado
            tom="aviso"
            explicacao="O parecer foi entregue, mas a consulta não pôde ser registrada. Fica fora do histórico da auditoria."
          >
            Falha ao registrar
          </SeloExplicado>
        ) : (
          <SeloExplicado
            tom="quieto"
            explicacao="Parecer emitido antes de o registro existir. Não há laudo nem o que verificar."
          >
            Sem registro
          </SeloExplicado>
        )}
      </LinhaRegistro>
    </div>
  );
};

const LinhaRegistro = ({ children, acoes }: { children: ReactNode; acoes?: ReactNode }) => (
  <div className="flex items-center gap-3">
    <span className="rotulo tracking-[0.16em] text-muted-foreground">Registro</span>
    {children}
    <span className="flex-1" />
    {acoes}
  </div>
);

/** Selo sem ação: a explicação abre sob o cursor e também pelo teclado. */
const SeloExplicado = ({ tom, explicacao, children }: { tom: TomSelo; explicacao: string; children: ReactNode }) => (
  <Tooltip>
    <TooltipTrigger
      delay={400}
      render={
        <span
          tabIndex={0}
          className="cursor-help rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/30"
        />
      }
    >
      <Selo tom={tom}>{children}</Selo>
    </TooltipTrigger>
    <TooltipContent className="max-w-72">{explicacao}</TooltipContent>
  </Tooltip>
);

const ROTULO: Record<"integro" | "nao_confere" | "nao_encontrado", string> = {
  integro: "Registrado · íntegro",
  nao_confere: "Registro não confere",
  nao_encontrado: "Registro não encontrado",
};

const Registrado = ({ queryId, className }: { queryId: string; className: string }) => {
  const { estado, tentarDeNovo } = useRegistro(queryId);
  const [laudoAberto, setLaudoAberto] = useState(false);
  const painelRef = useRef<HTMLDivElement>(null);

  if (estado.tipo === "carregando") {
    return (
      <div className={className}>
        <LinhaRegistro>
          <Selo tom="quieto" aria-busy="true">
            Conferindo registro…
          </Selo>
        </LinhaRegistro>
      </div>
    );
  }

  if (estado.tipo === "indisponivel") {
    return (
      <div className={className}>
        <LinhaRegistro>
          <button
            type="button"
            onClick={tentarDeNovo}
            title={`${estado.motivo} O registro não pôde ser conferido agora. Clique para tentar de novo.`}
            className={classeSeloBotao("quieto")}
          >
            <IconeSelo tom="quieto" />
            <span className="rotulo font-medium tracking-[0.12em]">Registro não conferido</span>
          </button>
        </LinhaRegistro>
      </div>
    );
  }

  const tom: TomSelo = estado.tipo === "integro" ? "ok" : "ruim";
  const temDossie = estado.tipo !== "nao_encontrado";

  // O painel abre para baixo, possivelmente além da vista: ao fim da transição
  // (300 ms), traz para dentro — como a trilha.
  const aoAbrir = (aberto: boolean) => {
    if (!aberto) return;
    window.setTimeout(() => painelRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }), 330);
  };

  return (
    <div className={className}>
      <Collapsible onOpenChange={aoAbrir}>
        <LinhaRegistro
          acoes={
            temDossie && (
              <Button
                type="button"
                variant="ghost"
                size="xs"
                onClick={() => setLaudoAberto(true)}
                title="Gerar o laudo desta consulta, para anexar ao papel de trabalho"
                className="-mr-1.5"
              >
                <FileText />
                <span className="rotulo tracking-[0.1em]">Laudo</span>
              </Button>
            )
          }
        >
          <CollapsibleTrigger
            title="Ver o que ficou registrado desta consulta"
            className={cn(classeSeloBotao(tom), "group/registro")}
          >
            <IconeSelo tom={tom} />
            <span className="rotulo font-medium tracking-[0.12em]">{ROTULO[estado.tipo]}</span>
            <ChevronDown className="size-[13px] shrink-0 transition-transform duration-300 ease-saida group-data-[panel-open]/registro:rotate-180" />
          </CollapsibleTrigger>
        </LinhaRegistro>

        <CollapsibleContent
          ref={painelRef}
          className={cn(
            "h-(--collapsible-panel-height) overflow-hidden transition-[height,opacity] duration-300 ease-saida",
            "data-[starting-style]:h-0 data-[starting-style]:opacity-0 data-[ending-style]:h-0 data-[ending-style]:opacity-0",
          )}
        >
          <div className="pt-3.5 pb-0.5">
            <PainelRegistro estado={estado} queryId={queryId} />
          </div>
        </CollapsibleContent>
      </Collapsible>

      {temDossie && <LaudoDialog queryId={queryId} open={laudoAberto} onOpenChange={setLaudoAberto} />}
    </div>
  );
};

const Termo = ({ children }: { children: ReactNode }) => (
  <dt className="rotulo tracking-[0.1em] text-muted-foreground">{children}</dt>
);

const Valor = ({ className, children }: { className?: string; children: ReactNode }) => (
  <dd className={cn("text-[14.5px] leading-normal", className)}>{children}</dd>
);

/** O que ficou registrado da consulta, em linguagem de auditor. */
const PainelRegistro = ({
  estado,
  queryId,
}: {
  estado: Extract<EstadoRegistro, { tipo: "integro" | "nao_confere" | "nao_encontrado" }>;
  queryId: string;
}) => {
  if (estado.tipo === "nao_encontrado") {
    return (
      <section aria-label="O que ficou registrado" className="flex flex-col gap-3.5 rounded-lg border bg-background px-[18px] py-4">
        <p className="flex items-start gap-2 text-[14.5px] leading-normal">
          <AlertTriangle aria-hidden className="mt-1 size-3.5 shrink-0 text-destructive" />
          <span>
            O parecer guarda o número desta consulta (nº {numeroConsulta(queryId)}), mas o registro dela não está
            neste computador: pode ter sido apagado. Sem ele não há laudo nem o que verificar.
          </span>
        </p>
      </section>
    );
  }

  const { dossie } = estado;
  const integro = estado.tipo === "integro";

  return (
    <section aria-label="O que ficou registrado" className="flex flex-col gap-3.5 rounded-lg border bg-background px-[18px] py-4">
      <dl className="grid grid-cols-[150px_minmax(0,1fr)] items-baseline gap-x-3.5 gap-y-3">
        <Termo>Registrado em</Termo>
        <Valor>{registradoEm(dossie.timestamp_iso)}</Valor>
        <Termo>O que o sistema leu</Termo>
        <Valor>{oQueFoiLido(dossie)}</Valor>
        <Termo>Situação</Termo>
        <Valor className="flex items-start gap-2">
          {integro ? (
            <>
              <Tickmark className="mt-1 size-3.5" />
              <span>Íntegro: não foi alterado desde que foi gravado.</span>
            </>
          ) : (
            <>
              <AlertTriangle aria-hidden className="mt-1 size-3.5 shrink-0 text-destructive" />
              <span>
                Não confere: o registro foi alterado depois de gravado, ou é anterior ao código de verificação atual.
              </span>
            </>
          )}
        </Valor>
      </dl>
      <p className="border-t pt-3 text-[12.5px] leading-normal text-muted-foreground">
        {integro
          ? "O laudo traz esses dados em formato de papel de trabalho, com um código de verificação no final para guardar fora do sistema."
          : "O laudo avisa que o registro não confere. A verificação do acervo fica indisponível."}
      </p>
    </section>
  );
};
