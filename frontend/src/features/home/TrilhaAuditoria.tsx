import { useEffect, useState, type Ref } from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "cn";
import { CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { STAGE_LABELS, type ChatStage } from "@/services/apiService";
import type { EtapaRegistrada } from "@/types/audit";
import { formatarTempo, type EtapaViva } from "./trilha";

/**
 * Trilha de auditoria da consulta.
 *
 * Cada etapa que o backend executa antes de responder (classificar a
 * pergunta, reformular, buscar no acervo, calcular, redigir) vira uma linha
 * com o tickmark do auditor — o sinal de "conferido" do papel de trabalho — e
 * o tempo que levou. Durante a consulta ela mostra que o sistema está
 * trabalhando e em quê; depois fica registrada junto do parecer, recolhida
 * num resumo ("Parecer emitido em 48 s"), para quem quiser conferir como a
 * resposta foi produzida.
 *
 * O texto é todo em rótulo mono (caixa-alta): é registro do sistema, não
 * prosa, e fica visualmente separado do parecer em serif.
 */

const CONCLUIDA: Record<ChatStage, string> = {
  analisando: "Acervo inteiro lido",
  roteando: "Pergunta classificada",
  roteado: "Pergunta classificada",
  reescrevendo: "Pergunta reformulada para a busca",
  buscando: "Acervo consultado",
  calculando: "Cálculo executado sobre os dados",
  gerando: "Parecer redigido",
};

/** `STAGE_LABELS` vem em minúsculas; o rótulo mono põe em caixa-alta. */
const emAndamento = (etapa: ChatStage) => `${STAGE_LABELS[etapa]}…`;

/** Relógio que só anda enquanto há etapa em andamento. */
const useAgora = (ativo: boolean) => {
  const [agora, setAgora] = useState(() => performance.now());

  useEffect(() => {
    if (!ativo) return;
    const timer = window.setInterval(() => setAgora(performance.now()), 100);
    return () => window.clearInterval(timer);
  }, [ativo]);

  return agora;
};

/** O tickmark: desenhado como traço de caneta quando a etapa é conferida. */
export const Tickmark = ({ className = "size-4" }: { className?: string }) => (
  <svg viewBox="0 0 16 16" aria-hidden className={cn("shrink-0 text-primary", className)}>
    <path
      d="M2.9 8.4c1.2.9 2.3 2 3.3 3.4C8 8.3 10.2 5.6 13.3 3.6"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeDasharray="22"
      className="animate-tick"
    />
  </svg>
);

/** Três pontos que se acendem em sequência: o sistema está trabalhando. */
export const Pontos = () => (
  <span aria-hidden className="inline-flex shrink-0 items-center gap-[3px]">
    {[0, 1, 2].map((i) => (
      <span
        key={i}
        className="size-[5px] rounded-full bg-primary animate-ponto"
        style={{ animationDelay: `${i * 160}ms` }}
      />
    ))}
  </span>
);

interface Linha {
  etapa: ChatStage;
  ms: number;
  detalhe?: string;
  ativa: boolean;
}

const LinhaEtapa = ({ linha }: { linha: Linha }) => (
  <li className="flex items-center gap-3 animate-aparecer">
    <span className="grid w-[18px] shrink-0 place-items-center">
      {linha.ativa ? <Pontos /> : <Tickmark />}
    </span>
    <span className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-2 rotulo tracking-[0.1em]">
      <span className={linha.ativa ? "texto-varredura font-medium" : "text-foreground/80"}>
        {linha.ativa ? emAndamento(linha.etapa) : CONCLUIDA[linha.etapa]}
      </span>
      {linha.detalhe && <span className="text-muted-foreground">· {linha.detalhe}</span>}
    </span>
    <span className="rotulo shrink-0 tabular-nums tracking-[0.06em] text-muted-foreground">
      {formatarTempo(linha.ms)}
    </span>
  </li>
);

const ListaEtapas = ({ linhas }: { linhas: Linha[] }) => (
  <ol className="flex flex-col gap-2.5" aria-label="Trilha da consulta">
    {linhas.map((l, i) => (
      <LinhaEtapa key={`${l.etapa}-${i}`} linha={l} />
    ))}
  </ol>
);

/**
 * Trilha durante a consulta. Enquanto o parecer não começou a ser escrito,
 * mostra todas as etapas; quando o texto começa a chegar, recolhe para uma
 * linha só — os tickmarks do que já foi feito e a etapa corrente — para não
 * empurrar o parecer para baixo.
 */
export const TrilhaViva = ({
  trilha,
  compacta,
}: {
  trilha: EtapaViva[];
  compacta: boolean;
}) => {
  const agora = useAgora(trilha.some((e) => e.fim === undefined));

  if (trilha.length === 0) {
    return (
      <p className="flex items-center gap-3">
        <span className="grid w-[18px] shrink-0 place-items-center">
          <Pontos />
        </span>
        <span className="rotulo tracking-[0.1em] texto-varredura font-medium">
          Conectando ao motor de auditoria…
        </span>
      </p>
    );
  }

  const linhas: Linha[] = trilha.map((e) => ({
    etapa: e.etapa,
    // O relógio anda a cada 100ms: logo que uma etapa começa ele ainda pode
    // estar atrás do `inicio` dela, o que aparecia como "-0,0 s".
    ms: Math.max(0, (e.fim ?? agora) - e.inicio),
    detalhe: e.detalhe,
    ativa: e.fim === undefined,
  }));

  if (compacta) {
    const atual = linhas[linhas.length - 1];
    const feitas = linhas.slice(0, -1);
    return (
      <div className="flex items-center gap-3" aria-label="Trilha da consulta">
        <span
          className="flex min-w-[18px] items-center -space-x-1.5"
          title={feitas.map((l) => CONCLUIDA[l.etapa]).join(" · ")}
        >
          {feitas.map((_, i) => (
            <Tickmark key={i} className="size-3.5" />
          ))}
        </span>
        <span className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-2 rotulo tracking-[0.1em]">
          <span className={atual.ativa ? "texto-varredura font-medium" : "text-foreground/80"}>
            {atual.ativa ? emAndamento(atual.etapa) : CONCLUIDA[atual.etapa]}
          </span>
          {atual.detalhe && <span className="text-muted-foreground">· {atual.detalhe}</span>}
        </span>
        <span className="rotulo shrink-0 tabular-nums tracking-[0.06em] text-muted-foreground">
          {formatarTempo(atual.ms)}
        </span>
      </div>
    );
  }

  return <ListaEtapas linhas={linhas} />;
};

const tempoTotal = (trilha: EtapaRegistrada[]) => trilha.reduce((soma, e) => soma + e.ms, 0);

/**
 * Gatilho da trilha gravada junto do parecer. Vive dentro de um `Collapsible`
 * que quem monta o rodapé fornece, para dividir a linha com os trechos
 * consultados: com eles, só o tickmark e o tempo (o resto vai no `title`); sem
 * eles, a frase inteira.
 */
export const TrilhaGatilho = ({
  trilha,
  compacto,
}: {
  trilha: EtapaRegistrada[];
  compacto: boolean;
}) => {
  const total = formatarTempo(tempoTotal(trilha));
  const rota = trilha.find((e) => e.etapa === "roteando")?.detalhe;
  const frase = `Parecer emitido em ${total}${rota ? ` · ${rota}` : ""}`;

  return (
    <CollapsibleTrigger
      title={`${frase}. Ver a trilha da consulta.`}
      className={cn(
        "group/trilha ml-auto flex shrink-0 cursor-pointer items-center gap-2 rounded-sm pt-[5px] outline-none",
        "focus-visible:ring-3 focus-visible:ring-ring/30",
      )}
    >
      <Tickmark className="size-3.5" />
      <span className="rotulo tracking-[0.1em] text-muted-foreground transition-colors duration-150 group-hover/trilha:text-foreground">
        {compacto ? (
          <span className="tabular-nums">{total}</span>
        ) : (
          <>
            Parecer emitido em <span className="tabular-nums text-foreground">{total}</span>
            {rota && <> · {rota}</>}
          </>
        )}
      </span>
      <ChevronDown
        className={cn(
          "size-3.5 shrink-0 text-muted-foreground transition-transform duration-300 ease-saida",
          "group-data-[panel-open]/trilha:rotate-180",
        )}
      />
    </CollapsibleTrigger>
  );
};

/** A lista completa de etapas, que abre sob o rodapé do parecer. */
export const TrilhaPainel = ({
  trilha,
  ref,
}: {
  trilha: EtapaRegistrada[];
  ref?: Ref<HTMLDivElement>;
}) => (
  <CollapsibleContent
    ref={ref}
    className={cn(
      "h-(--collapsible-panel-height) overflow-hidden transition-[height,opacity] duration-300 ease-saida",
      "data-[starting-style]:h-0 data-[starting-style]:opacity-0 data-[ending-style]:h-0 data-[ending-style]:opacity-0",
    )}
  >
    <div className="pt-4 pb-0.5">
      <ListaEtapas
        linhas={trilha.map((e) => ({
          etapa: e.etapa,
          ms: e.ms,
          detalhe: e.detalhe,
          ativa: false,
        }))}
      />
    </div>
  </CollapsibleContent>
);
