import { useCallback, useState } from "react";
import { ChevronDown, ChevronUp, Minus, Plus, X } from "lucide-react";
import { cn } from "cn";
import { Button } from "@/components/ui/button";
import { useVisualizador, type EstadoVisualizador } from "@/context/visualizadorContext";
import { PaginasPdf } from "./PaginasPdf";
import { ROTULO_MARCACAO, temDestaque, type Marcacao } from "./marcacoes";

/** Passos do zoom. 1 = a página ocupa a largura do painel. */
const ZOOMS = [0.5, 0.75, 1, 1.25, 1.5, 2, 3];

/**
 * O leitor de documentos (Etapa 4, rastreabilidade visual): o PDF do acervo ao
 * lado da conversa, aberto na página citada, com o trecho destacado e a
 * justificativa sobre ele.
 *
 * O cabeçalho repete a forma do terminal (título em serif, linha de rótulos
 * abaixo) e leva só o que o leitor precisa: de qual trecho citado se trata, onde
 * se está no documento e o zoom. O que aparece é sempre a cópia indexada do
 * arquivo, que é a que o modelo leu.
 */
export const VisualizadorDocumento = ({ estado }: { estado: EstadoVisualizador }) => {
  const { fechar, selecionarMarcacao } = useVisualizador();
  const { arquivo, marcacoes, pedido } = estado;

  const [zoom, setZoom] = useState(1);
  const [paginas, setPaginas] = useState<{ arquivo: string; atual: number; total: number }>();
  // A nota sobre a página fecha só para o trecho atual: o próximo pedido a traz de volta.
  const [notaFechadaNoPedido, setNotaFechadaNoPedido] = useState<number>();
  const notaAberta = notaFechadaNoPedido !== pedido;

  const posicao = marcacoes.findIndex((m) => m.id === estado.ativa);
  const ativa = posicao >= 0 ? marcacoes[posicao] : undefined;
  const lidas = paginas?.arquivo === arquivo ? paginas : undefined;

  const aoMudarDePagina = useCallback(
    (atual: number, total: number) =>
      setPaginas((p) => (p?.arquivo === arquivo && p.atual === atual && p.total === total ? p : { arquivo, atual, total })),
    [arquivo],
  );

  /** Clique num destaque: traz o trecho para o foco; no que já está em foco, abre ou fecha a nota. */
  const aoSelecionar = useCallback(
    (id: string) => {
      if (id === estado.ativa) setNotaFechadaNoPedido((fechada) => (fechada === pedido ? undefined : pedido));
      else selecionarMarcacao(id);
    },
    [estado.ativa, pedido, selecionarMarcacao],
  );

  const fecharNota = useCallback(() => setNotaFechadaNoPedido(pedido), [pedido]);

  /** Anda entre os trechos citados no parecer, dando a volta no fim; troca de documento se for preciso. */
  const irParaTrecho = (passo: 1 | -1) => {
    const n = marcacoes.length;
    const destino = posicao < 0 ? (passo > 0 ? 0 : n - 1) : (posicao + passo + n) % n;
    selecionarMarcacao(marcacoes[destino].id);
  };

  const indiceZoom = ZOOMS.indexOf(zoom);

  return (
    <section aria-label="Documento" className="flex h-full w-full min-w-0 flex-col">
      <header className="h-[110px] shrink-0 border-b bg-background">
        <div className="flex h-full flex-col justify-center gap-2 px-6">
          <div className="flex items-center gap-3">
            <h2 className="min-w-0 truncate font-heading text-[29px] leading-none font-medium tracking-[-0.005em]">
              Documento
            </h2>
            <div className="ml-auto flex shrink-0 items-center gap-0.5">
              {marcacoes.length > 0 && (
                <div role="group" aria-label="Trechos citados no parecer" className="flex items-center gap-0.5">
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    onClick={() => irParaTrecho(-1)}
                    disabled={marcacoes.length < 2 && posicao >= 0}
                    title="Trecho citado anterior"
                    aria-label="Trecho citado anterior"
                  >
                    <ChevronUp />
                  </Button>
                  <span aria-live="polite" className="rotulo min-w-[92px] text-center tabular-nums tracking-[0.1em] text-muted-foreground">
                    {posicao >= 0
                      ? `trecho ${posicao + 1} de ${marcacoes.length}`
                      : `${marcacoes.length} ${marcacoes.length === 1 ? "trecho" : "trechos"}`}
                  </span>
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    onClick={() => irParaTrecho(1)}
                    disabled={marcacoes.length < 2 && posicao >= 0}
                    title="Próximo trecho citado"
                    aria-label="Próximo trecho citado"
                  >
                    <ChevronDown />
                  </Button>
                </div>
              )}
              <Button variant="ghost" size="icon-sm" onClick={fechar} title="Fechar o documento" aria-label="Fechar o documento">
                <X />
              </Button>
            </div>
          </div>

          <div className="flex min-h-[26px] items-center gap-3">
            <p key={arquivo} className="flex min-w-0 flex-1 items-baseline gap-2.5 animate-surgir">
              {/* O nome do arquivo é referência a conferir: mono e na caixa em que foi gravado, não em versalete. */}
              <span title={arquivo} className="min-w-0 truncate font-mono text-[11.5px] text-foreground/80">
                {arquivo}
              </span>
              {lidas && (
                <span className="rotulo shrink-0 tabular-nums tracking-[0.1em] text-muted-foreground">
                  página {lidas.atual} de {lidas.total}
                </span>
              )}
            </p>
            <div role="group" aria-label="Zoom" className="flex shrink-0 items-center">
              <Button
                variant="ghost"
                size="icon-xs"
                onClick={() => setZoom(ZOOMS[indiceZoom - 1])}
                disabled={indiceZoom <= 0}
                title="Diminuir"
                aria-label="Diminuir o zoom"
              >
                <Minus />
              </Button>
              <Button
                variant="ghost"
                size="xs"
                onClick={() => setZoom(1)}
                title="Ajustar à largura do painel"
                className="min-w-[46px] px-1"
              >
                <span className="rotulo tabular-nums tracking-[0.06em]">{Math.round(zoom * 100)}%</span>
              </Button>
              <Button
                variant="ghost"
                size="icon-xs"
                onClick={() => setZoom(ZOOMS[indiceZoom + 1])}
                disabled={indiceZoom >= ZOOMS.length - 1}
                title="Aumentar"
                aria-label="Aumentar o zoom"
              >
                <Plus />
              </Button>
            </div>
          </div>
        </div>
      </header>

      {ativa && !temDestaque(ativa) && <TrechoSemDestaque key={ativa.id} marcacao={ativa} totalDePaginas={lidas?.total} />}

      {/* O fundo mais fundo da interface (o da barra lateral): as folhas ficam por cima dele. */}
      <div className="min-h-0 flex-1 bg-sidebar">
        <PaginasPdf
          key={arquivo}
          arquivo={arquivo}
          marcacoes={marcacoes}
          ativa={ativa}
          pagina={estado.pagina}
          pedido={pedido}
          zoom={zoom}
          notaAberta={notaAberta}
          onSelecionar={aoSelecionar}
          onFecharNota={fecharNota}
          onPaginas={aoMudarDePagina}
        />
      </div>
    </section>
  );
};

/**
 * O trecho em foco não tem o que destacar. Em vez de marcar um lugar aproximado,
 * o leitor diz o que se sabe: a justificativa (que iria na nota sobre a página)
 * e por que não há marca — sem confundir "o modelo indicou" com "o sistema
 * conferiu".
 */
const TrechoSemDestaque = ({ marcacao, totalDePaginas }: { marcacao: Marcacao; totalDePaginas?: number }) => {
  const naoLocalizado = marcacao.situacao === "nao_localizado";
  const { pagina } = marcacao;

  let explicacao: string;
  if (!naoLocalizado) {
    explicacao = `O trecho foi conferido no texto da página ${pagina ?? "?"}, mas não há posição gravada para destacá-lo.`;
  } else if (!pagina) {
    explicacao = "O sistema não achou este trecho no documento, e o modelo não indicou página. Confira na fonte antes de usar.";
  } else if (totalDePaginas && pagina > totalDePaginas) {
    explicacao = `O sistema não achou este trecho no documento. O modelo indicou a página ${pagina}, que não existe aqui (são ${totalDePaginas}).`;
  } else {
    explicacao = `O sistema não achou este trecho no documento. A página ${pagina} é a que o modelo indicou, e não foi conferida.`;
  }

  return (
    <div
      role="note"
      className={cn(
        "shrink-0 border-b px-6 py-3 animate-surgir",
        naoLocalizado ? "border-achado/30 bg-achado/10" : "bg-card",
      )}
    >
      <p className={cn("rotulo flex items-center gap-2 font-medium tracking-[0.14em]", naoLocalizado ? "text-achado" : "text-primary")}>
        {naoLocalizado && <span aria-hidden className="size-1.5 shrink-0 rounded-full bg-achado" />}
        {ROTULO_MARCACAO[marcacao.tipo]} · {naoLocalizado ? "trecho não localizado" : "sem posição para destacar"}
      </p>
      {marcacao.motivo && <p className="mt-1.5 text-[13.5px] leading-[1.45] text-pretty">{marcacao.motivo}</p>}
      <p className="mt-1.5 text-[12.5px] leading-normal text-muted-foreground">{explicacao}</p>
    </div>
  );
};
