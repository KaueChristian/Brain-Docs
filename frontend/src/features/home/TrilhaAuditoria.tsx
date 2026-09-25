import { useEffect, useState } from "react";
import { ChevronDown } from "lucide-react";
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
 */

const CONCLUIDA: Record<ChatStage, string> = {
  roteando: "Pergunta classificada",
  roteado: "Pergunta classificada",
  reescrevendo: "Pergunta reformulada para a busca",
  buscando: "Acervo consultado",
  calculando: "Cálculo executado sobre os dados",
  gerando: "Parecer redigido",
};

/** `STAGE_LABELS` vem em minúsculas (antes era exibido em versalete). */
const emAndamento = (etapa: ChatStage) => {
  const rotulo = STAGE_LABELS[etapa];
  return rotulo.charAt(0).toUpperCase() + rotulo.slice(1);
};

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
  <svg viewBox="0 0 16 16" aria-hidden className={`shrink-0 text-theme ${className}`}>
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

const Girando = () => (
  <span aria-hidden className="grid size-4 shrink-0 place-items-center">
    <span className="size-3 rounded-full border-[1.5px] border-theme/20 border-t-theme animate-spin" />
  </span>
);

interface Linha {
  etapa: ChatStage;
  ms: number;
  detalhe?: string;
  ativa: boolean;
}

const LinhaEtapa = ({ linha, ultima }: { linha: Linha; ultima: boolean }) => (
  <li className="relative flex items-start gap-2.5 animate-surgir">
    {/* Fio que liga uma etapa à seguinte, como a coluna de um papel de trabalho. */}
    {!ultima && (
      <span aria-hidden className="absolute left-[7.5px] top-[19px] -bottom-[9px] w-px bg-fio" />
    )}
    <span className="mt-[2px]">{linha.ativa ? <Girando /> : <Tickmark />}</span>
    <span className="flex min-w-0 flex-wrap items-baseline gap-x-2 text-[13px] leading-snug">
      <span className={linha.ativa ? "texto-varredura font-medium" : "text-tinta/85"}>
        {linha.ativa ? emAndamento(linha.etapa) : CONCLUIDA[linha.etapa]}
      </span>
      {linha.detalhe && <span className="text-grafite">{linha.detalhe}</span>}
      <span className="font-mono text-[11px] tabular-nums text-grafite/80">
        {formatarTempo(linha.ms)}
      </span>
    </span>
  </li>
);

const ListaEtapas = ({ linhas }: { linhas: Linha[] }) => (
  <ol className="flex flex-col gap-2" aria-label="Trilha da consulta">
    {linhas.map((l, i) => (
      <LinhaEtapa key={`${l.etapa}-${i}`} linha={l} ultima={i === linhas.length - 1} />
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
      <p className="flex items-center gap-2.5 text-[13px]">
        <Girando />
        <span className="texto-varredura font-medium">Conectando ao motor de auditoria</span>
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
      <div className="flex items-center gap-2 text-[13px]" aria-label="Trilha da consulta">
        <span className="flex items-center -space-x-1.5" title={feitas.map((l) => CONCLUIDA[l.etapa]).join(" · ")}>
          {feitas.map((_, i) => (
            <Tickmark key={i} className="size-3.5" />
          ))}
        </span>
        <span className="flex min-w-0 flex-wrap items-baseline gap-x-2">
          <span className={atual.ativa ? "texto-varredura font-medium" : "text-tinta/85"}>
            {atual.ativa ? emAndamento(atual.etapa) : CONCLUIDA[atual.etapa]}
          </span>
          {atual.detalhe && <span className="text-grafite">{atual.detalhe}</span>}
          <span className="font-mono text-[11px] tabular-nums text-grafite/80">
            {formatarTempo(atual.ms)}
          </span>
        </span>
      </div>
    );
  }

  return <ListaEtapas linhas={linhas} />;
};

/** Trilha gravada junto do parecer: um resumo que abre a lista completa. */
export const TrilhaResumo = ({ trilha }: { trilha: EtapaRegistrada[] }) => {
  const [aberta, setAberta] = useState(false);

  const total = trilha.reduce((soma, e) => soma + e.ms, 0);
  const rota = trilha.find((e) => e.etapa === "roteando")?.detalhe;

  return (
    <div className="flex flex-col">
      <button
        type="button"
        onClick={() => setAberta((a) => !a)}
        aria-expanded={aberta}
        className="
          group inline-flex w-fit items-center gap-2 rounded-full border border-fio bg-white/60
          py-1 pl-2 pr-2.5 text-[12.5px] text-grafite outline-none cursor-pointer
          transition-colors duration-150 hover:border-theme/30 hover:text-tinta
          focus-visible:ring-3 focus-visible:ring-theme/30
        "
      >
        <Tickmark className="size-3.5" />
        <span>
          Parecer emitido em{" "}
          <span className="font-mono text-[11.5px] tabular-nums text-tinta">{formatarTempo(total)}</span>
          {rota && <> · {rota}</>}
        </span>
        <ChevronDown
          className={`size-3.5 transition-transform duration-300 ease-saida ${aberta ? "rotate-180" : ""}`}
        />
      </button>

      <div
        className={`grid transition-[grid-template-rows,opacity] duration-300 ease-saida ${
          aberta ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0"
        }`}
      >
        <div className="overflow-hidden" inert={!aberta}>
          <div className="pt-3 pb-1 pl-1">
            {aberta && (
              <ListaEtapas
                linhas={trilha.map((e) => ({ etapa: e.etapa, ms: e.ms, detalhe: e.detalhe, ativa: false }))}
              />
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
