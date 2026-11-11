import { useEffect, useState, type ReactNode, type TransitionEvent } from "react";
import { cn } from "cn";
import { useVisualizador, type EstadoVisualizador } from "@/context/visualizadorContext";
import { VisualizadorDocumento } from "@/features/visualizador/VisualizadorDocumento";

/**
 * Conversa e documento lado a lado (Etapa 4).
 *
 * Com o leitor aberto, a conversa fica com a coluna das capturas de referência
 * (684 px) e o documento com o resto, nunca menos de 460 px — antes disso quem
 * cede é a conversa. Se nem assim os dois cabem (painel abaixo de 880 px), o
 * leitor cobre a conversa em vez de espremer as duas colunas.
 *
 * O leitor abre e fecha como a barra lateral: a largura anima e o conteúdo, de
 * largura fixa e preso à direita, só é revelado — o PDF não é redesenhado a cada
 * quadro da animação. A transição só fica ligada durante o abrir e o fechar: ao
 * redimensionar a janela a divisão acompanha na hora, em vez de correr atrás.
 */
export const DualPaneLayout = ({ children }: { children: ReactNode }) => {
  const { estado } = useVisualizador();
  const aberto = estado !== undefined;

  // O que o leitor mostra: o estado atual ou, enquanto ele fecha, o último que
  // houve (o conteúdo continua na tela até a largura chegar a zero).
  const [mostrado, setMostrado] = useState<EstadoVisualizador | undefined>(estado);
  const [abertoAntes, setAbertoAntes] = useState(aberto);
  const [animando, setAnimando] = useState(false);

  if (estado && estado !== mostrado) setMostrado(estado);
  if (aberto !== abertoAntes) {
    // No mesmo render da troca de largura: a transição precisa estar no estilo
    // de chegada para a mudança animar.
    setAbertoAntes(aberto);
    setAnimando(true);
  }

  const concluir = () => {
    setAnimando(false);
    if (!aberto) setMostrado(undefined);
  };

  // Rede de proteção: se o `transitionend` não vier (janela oculta, largura que
  // não chegou a mudar), o leitor fechado não fica montado segurando o PDF.
  useEffect(() => {
    if (!animando) return;
    const espera = window.setTimeout(concluir, 450);
    return () => window.clearTimeout(espera);
    // `concluir` só lê `aberto`, que já está nas dependências.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [animando, aberto]);

  const aoTerminarTransicao = (e: TransitionEvent<HTMLElement>) => {
    if (e.target === e.currentTarget && e.propertyName === "width") concluir();
  };

  return (
    <div className="@container relative flex h-full overflow-hidden">
      <div className="h-full min-w-0 flex-1">{children}</div>

      <aside
        aria-label="Leitor de documentos"
        inert={!aberto}
        onTransitionEnd={aoTerminarTransicao}
        className={cn(
          "absolute inset-y-0 right-0 z-10 shrink-0 overflow-hidden bg-background",
          "@min-[880px]:relative @min-[880px]:inset-auto @min-[880px]:z-auto",
          animando && "transition-[width] duration-300 ease-saida",
          aberto ? "w-full border-l @min-[880px]:w-[max(460px,calc(100%-684px))]" : "w-0",
        )}
      >
        <div className="absolute inset-y-0 right-0 w-[100cqw] @min-[880px]:w-[max(460px,calc(100cqw-684px))]">
          {mostrado && <VisualizadorDocumento estado={mostrado} />}
        </div>
      </aside>
    </div>
  );
};
