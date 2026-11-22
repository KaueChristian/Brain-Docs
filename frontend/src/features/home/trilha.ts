import { ROTULO_ANALISE, type ChatStage, type StageInfo } from "@/services/apiService";
import type { EtapaRegistrada } from "@/types/audit";

/** Estado da trilha de auditoria da consulta (ver `TrilhaAuditoria.tsx`). */

export interface EtapaViva {
  etapa: ChatStage;
  inicio: number;
  fim?: number;
  detalhe?: string;
}

const ROTAS: Record<string, string> = {
  SEMANTIC: "rota documental",
  TABULAR: "rota tabular",
  HYBRID: "rota híbrida",
};

/**
 * Aplica um evento de etapa à trilha. `roteado` não é etapa própria: é o fim
 * de `roteando`, e traz a rota escolhida. As demais fecham a etapa aberta e
 * abrem a seguinte.
 */
export const avancarTrilha = (
  trilha: EtapaViva[],
  etapa: ChatStage,
  info: StageInfo,
  agora: number,
): EtapaViva[] => {
  if (etapa === "roteado") {
    return trilha.map((e, i) =>
      i === trilha.length - 1
        ? {
            ...e,
            fim: agora,
            detalhe: info.destination
              ? (ROTAS[info.destination] ?? info.destination.toLowerCase())
              : e.detalhe,
          }
        : e,
    );
  }

  const fechadas = trilha.map((e) => (e.fim === undefined ? { ...e, fim: agora } : e));
  const detalhe =
    info.fontes !== undefined
      ? `${info.fontes} ${info.fontes === 1 ? "trecho" : "trechos"} no contexto`
      : info.analise
        ? ROTULO_ANALISE[info.analise]
        : undefined;

  return [...fechadas, { etapa, inicio: agora, detalhe }];
};

/** Fecha a etapa em andamento e converte a trilha no formato gravado. */
export const encerrarTrilha = (trilha: EtapaViva[], agora: number): EtapaRegistrada[] =>
  trilha.map((e) => ({
    etapa: e.etapa,
    ms: Math.round((e.fim ?? agora) - e.inicio),
    ...(e.detalhe ? { detalhe: e.detalhe } : {}),
  }));

export const formatarTempo = (ms: number) => {
  const s = ms / 1000;
  if (s < 60) {
    return `${s.toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} s`;
  }
  const min = Math.floor(s / 60);
  return `${min} min ${String(Math.round(s % 60)).padStart(2, "0")} s`;
};
