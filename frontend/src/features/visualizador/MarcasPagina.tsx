import { memo, type CSSProperties } from "react";
import { X } from "lucide-react";
import { cn } from "cn";
import { Button } from "@/components/ui/button";
import type { CaixaTrecho } from "@/services/apiService";
import { ROTULO_MARCACAO, ehDesvio, inicioDaMarcacao, type Marcacao } from "./marcacoes";

/** As marcações que têm faixa numa página, cada uma com as faixas que caem nela. */
export type FaixasDaPagina = { marcacao: Marcacao; caixas: CaixaTrecho[] }[];

/*
 * As coordenadas vêm rentes às letras (a caixa de cada palavra). Uma folga
 * pequena, em fração da página, faz a faixa parecer marca-texto e não recorte.
 */
const FOLGA_X = 0.004;
const FOLGA_Y = 0.0018;

const posicaoDaFaixa = (c: CaixaTrecho): CSSProperties => ({
  left: `${(c.x0 - FOLGA_X) * 100}%`,
  top: `${(c.y0 - FOLGA_Y) * 100}%`,
  width: `${(c.x1 - c.x0 + 2 * FOLGA_X) * 100}%`,
  height: `${(c.y1 - c.y0 + 2 * FOLGA_Y) * 100}%`,
});

/**
 * O destaque dos trechos citados sobre uma página, e a nota do trecho em foco.
 *
 * Verde é fundamento do parecer (Base Normativa); âmbar é achado (Desvios
 * Materiais) — as mesmas duas cores, com o mesmo sentido, que o parecer usa na
 * conversa. Todas as marcações do parecer aparecem, mais fracas; a que está em
 * foco fica forte, sublinhada, e é traçada da esquerda para a direita quando o
 * leitor chega nela, como o marca-texto que a faz.
 *
 * A camada das faixas é multiplicada sobre a página (`mix-blend-multiply` no
 * grupo): a tinta do texto continua preta por baixo da cor, em vez de clarear.
 * A nota fica fora desse grupo, senão seria multiplicada junto.
 */
export const MarcasDaPagina = memo(function MarcasDaPagina({
  faixas,
  ativa,
  pedido,
  notaAberta,
  onSelecionar,
  onFecharNota,
}: {
  faixas: FaixasDaPagina;
  ativa?: Marcacao;
  /** Reinicia o traçado do destaque a cada vez que o leitor é mandado até ele. */
  pedido: number;
  notaAberta: boolean;
  onSelecionar: (id: string) => void;
  onFecharNota: () => void;
}) {
  const emFoco = faixas.find((f) => f.marcacao.id === ativa?.id);
  // A nota acompanha o COMEÇO do trecho: num trecho que atravessa a página, só a primeira a mostra.
  const comNota = emFoco && inicioDaMarcacao(emFoco.marcacao)?.pagina === emFoco.caixas[0]?.pagina;
  // A marcação em foco por último: fica por cima das outras, na cor e no clique.
  // Um fundamento e um desvio podem citar o MESMO trecho (visto ao vivo: a
  // revogação da Resolução 1.203/2009 é a base do parecer e o desvio apontado);
  // sem isto, o clique na faixa em foco caía sempre na outra.
  const emOrdem = emFoco ? [...faixas.filter((f) => f !== emFoco), emFoco] : faixas;

  return (
    <>
      <div className="pointer-events-none absolute inset-0 z-10 mix-blend-multiply">
        {emOrdem.map(({ marcacao, caixas }) => {
          const ativaAqui = marcacao.id === ativa?.id;
          const desvio = ehDesvio(marcacao);
          const descricao = `${ROTULO_MARCACAO[marcacao.tipo]}: ${marcacao.motivo || "trecho citado no parecer"}`;

          return caixas.map((caixa, i) => (
            <button
              // A chave muda com o pedido só na marcação em foco: é o que refaz o traçado.
              key={`${marcacao.id}-${i}-${ativaAqui ? pedido : ""}`}
              type="button"
              data-marcacao={marcacao.id}
              data-ativa={ativaAqui || undefined}
              // Uma marcação é um botão só para o teclado e o leitor de tela; as demais linhas repetem o clique.
              tabIndex={i === 0 ? 0 : -1}
              aria-hidden={i === 0 ? undefined : true}
              aria-label={i === 0 ? descricao : undefined}
              aria-pressed={i === 0 ? ativaAqui : undefined}
              title={ativaAqui ? undefined : "Ver por que este trecho foi citado"}
              onClick={() => onSelecionar(marcacao.id)}
              style={{ ...posicaoDaFaixa(caixa), animationDelay: ativaAqui ? `${Math.min(i, 8) * 70}ms` : undefined }}
              className={cn(
                "pointer-events-auto absolute origin-left cursor-pointer rounded-[2px] border-b-2 outline-none",
                "transition-[background-color,border-color] duration-200 ease-saida",
                "focus-visible:ring-2 focus-visible:ring-ring/60",
                desvio
                  ? ativaAqui
                    ? "border-achado bg-achado/30"
                    : "border-transparent bg-achado/15 hover:bg-achado/25"
                  : ativaAqui
                    ? "border-primary bg-primary/30"
                    : "border-transparent bg-primary/15 hover:bg-primary/25",
                ativaAqui && "animate-marcar",
              )}
            />
          ));
        })}
      </div>

      {comNota && notaAberta && (
        <NotaDaMarcacao key={pedido} marcacao={emFoco.marcacao} caixas={emFoco.caixas} onFechar={onFecharNota} />
      )}
    </>
  );
});

/** Abaixo desta altura da página a nota não cabe embaixo do trecho, e vai para cima dele. */
const LIMITE_PARA_NOTA_ABAIXO = 0.74;

/**
 * A justificativa sobreposta ao documento, colada ao trecho: o que ele
 * fundamenta, ou por que foi apontado como desvio. É o que dispensa voltar à
 * conversa para entender a marca (requisito da rastreabilidade visual).
 * Cobre o texto logo abaixo do trecho, por isso fecha.
 */
const NotaDaMarcacao = ({
  marcacao,
  caixas,
  onFechar,
}: {
  marcacao: Marcacao;
  caixas: CaixaTrecho[];
  onFechar: () => void;
}) => {
  const desvio = ehDesvio(marcacao);
  const esquerda = Math.min(...caixas.map((c) => c.x0));
  const topo = Math.min(...caixas.map((c) => c.y0));
  const base = Math.max(...caixas.map((c) => c.y1));
  const abaixo = base < LIMITE_PARA_NOTA_ABAIXO;

  const posicao: CSSProperties & Record<"--nota-largura", string> = {
    "--nota-largura": "min(340px, calc(100% - 16px))",
    width: "var(--nota-largura)",
    // Alinhada ao começo do trecho, sem sair da página.
    left: `max(8px, min(${(esquerda * 100).toFixed(3)}%, calc(100% - var(--nota-largura) - 8px)))`,
    ...(abaixo
      ? { top: `calc(${(base * 100).toFixed(3)}% + 9px)` }
      : { bottom: `calc(${((1 - topo) * 100).toFixed(3)}% + 9px)` }),
  };

  return (
    <aside
      role="note"
      aria-label={`${ROTULO_MARCACAO[marcacao.tipo]} — por que este trecho foi marcado`}
      data-nota={marcacao.id}
      style={posicao}
      className={cn(
        "absolute z-20 overflow-hidden rounded-lg border bg-card text-card-foreground shadow-md animate-surgir",
        desvio ? "border-achado/45" : "border-primary/35",
      )}
    >
      <span aria-hidden className={cn("absolute inset-y-0 left-0 w-0.5", desvio ? "bg-achado" : "bg-primary")} />
      <div className="flex items-start gap-2 py-2.5 pr-1.5 pl-4">
        <div className="min-w-0 flex-1">
          <p className={cn("rotulo flex items-center gap-2 font-medium tracking-[0.14em]", desvio ? "text-achado" : "text-primary")}>
            {desvio && <span aria-hidden className="size-1.5 shrink-0 rounded-full bg-achado" />}
            {ROTULO_MARCACAO[marcacao.tipo]}
          </p>
          <p className="mt-1.5 text-[13.5px] leading-[1.45] text-pretty break-words">
            {marcacao.motivo || "Trecho citado como fundamento do parecer."}
          </p>
          <p className="rotulo mt-2 border-t pt-2 tracking-[0.08em] text-muted-foreground">{situacaoDaMarcacao(marcacao)}</p>
        </div>
        <Button
          variant="ghost"
          size="icon-xs"
          onClick={onFechar}
          title="Fechar a nota (clique no trecho para reabrir)"
          aria-label="Fechar a nota"
          className="-mt-0.5 shrink-0"
        >
          <X />
        </Button>
      </div>
    </aside>
  );
};

/** O que o sistema apurou sobre o lugar do trecho, no mesmo vocabulário do parecer. */
const situacaoDaMarcacao = (m: Marcacao) => {
  if (m.situacao === "local_corrigido") {
    return m.paginaDeclarada && m.paginaDeclarada !== m.pagina
      ? `referência corrigida · o modelo indicou a página ${m.paginaDeclarada}`
      : "referência corrigida · o modelo indicou outro arquivo";
  }
  return `trecho conferido no documento · página ${m.pagina ?? "?"}`;
};
