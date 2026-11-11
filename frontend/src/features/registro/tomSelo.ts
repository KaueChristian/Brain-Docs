import { cn } from "cn";

/**
 * Selo do registro: a mesma forma do selo de fonte (rótulo mono, borda e fundo
 * no tom do estado), com o tickmark no lugar do ícone. Uma cor por estado, só
 * dos tokens que já existem:
 *   ok      verde da marca   — o registro confere com o código gravado
 *   ruim    destructive      — não confere (alterado, ou anterior ao código atual)
 *   aviso   achado           — a consulta não pôde ser registrada
 *   quieto  muted, tracejado — não há registro (ou ainda não foi conferido)
 */
export type TomSelo = "ok" | "ruim" | "aviso" | "quieto";

const TOM: Record<TomSelo, string> = {
  ok: "border-primary bg-primary/[0.07] text-primary",
  ruim: "border-destructive bg-destructive/[0.07] text-destructive",
  aviso: "border-achado bg-achado/[0.07] text-achado",
  quieto: "border-dashed border-muted-foreground bg-transparent text-muted-foreground",
};

const SOB_O_CURSOR: Record<TomSelo, string> = {
  ok: "hover:bg-primary/[0.13]",
  ruim: "hover:bg-destructive/[0.13]",
  aviso: "hover:bg-achado/[0.13]",
  quieto: "hover:bg-muted",
};

const FORMA = "inline-flex h-[26px] shrink-0 items-center gap-2 rounded-md border pr-2.5 pl-[9px]";

export const classeSelo = (tom: TomSelo) => cn(FORMA, TOM[tom]);

/** O selo quando ele é um botão (abre o painel do registro, ou tenta de novo). */
export const classeSeloBotao = (tom: TomSelo) =>
  cn(
    FORMA,
    "cursor-pointer outline-none transition-colors duration-150 focus-visible:ring-3 focus-visible:ring-ring/30",
    TOM[tom],
    SOB_O_CURSOR[tom],
  );
