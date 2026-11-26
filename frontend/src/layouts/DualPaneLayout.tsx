import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent,
  type PointerEvent,
  type ReactNode,
  type TransitionEvent,
} from "react";
import { cn } from "cn";
import { useVisualizador, type EstadoVisualizador } from "@/context/visualizadorContext";
import { VisualizadorDocumento } from "@/features/visualizador/VisualizadorDocumento";

/** Preferência de largura do leitor de documentos (px), lembrada entre sessões. */
const CHAVE_LARGURA = "brain-docs:largura-leitor";
/** Menor largura útil do leitor (cabeçalho "Documento" + controles sem quebrar). */
const MIN_LEITOR = 360;
/** Menor largura reservada à conversa ao lado do leitor no modo dividido (≥ 880 px). */
const MIN_CONVERSA = 400;
/** Passo de ajuste pelo teclado (px) no divisor; com Shift, 2,5× maior. */
const PASSO_TECLADO = 32;
const PASSO_TECLADO_GRANDE = 80;

const lerLarguraSalva = (): number | undefined => {
  try {
    const bruto = localStorage.getItem(CHAVE_LARGURA);
    if (!bruto) return undefined;
    const valor = Number(bruto);
    return Number.isFinite(valor) && valor >= MIN_LEITOR ? Math.round(valor) : undefined;
  } catch {
    return undefined;
  }
};

const salvarLargura = (valor: number | undefined) => {
  try {
    if (valor === undefined) localStorage.removeItem(CHAVE_LARGURA);
    else localStorage.setItem(CHAVE_LARGURA, String(Math.round(valor)));
  } catch {
    // Preferência de conveniência: sem armazenamento, só não é lembrada.
  }
};

const limitarLargura = (desejada: number, larguraContainer: number) => {
  const maximo = Math.max(MIN_LEITOR, Math.floor(larguraContainer - MIN_CONVERSA));
  return Math.min(maximo, Math.max(MIN_LEITOR, Math.round(desejada)));
};

/**
 * Conversa e documento lado a lado (Etapa 4).
 *
 * Com o leitor aberto, por padrão a conversa fica com a coluna das capturas de
 * referência (684 px) e o documento com o resto, nunca menos de 460 px — antes
 * disso quem cede é a conversa. O usuário pode arrastar o divisor central (ou
 * usar as setas com o divisor em foco) para redimensionar o leitor entre
 * `MIN_LEITOR` e `100% - MIN_CONVERSA`, com a largura lembrada em `localStorage`;
 * clique duplo (ou Enter) restaura a proporção padrão. Se nem assim os dois
 * cabem (painel abaixo de 880 px), o leitor cobre a conversa em vez de espremer
 * as duas colunas.
 *
 * O leitor abre e fecha como a barra lateral: a largura anima e o conteúdo, de
 * largura fixa e preso à direita, só é revelado — o PDF não é redesenhado a cada
 * quadro da animação. A transição só fica ligada durante o abrir e o fechar: ao
 * redimensionar a janela ou arrastar o divisor, a divisão acompanha na hora, em
 * vez de correr atrás.
 */
export const DualPaneLayout = ({ children }: { children: ReactNode }) => {
  const { estado } = useVisualizador();
  const aberto = estado !== undefined;

  // O que o leitor mostra: o estado atual ou, enquanto ele fecha, o último que
  // houve (o conteúdo continua na tela até a largura chegar a zero).
  const [mostrado, setMostrado] = useState<EstadoVisualizador | undefined>(estado);
  const [abertoAntes, setAbertoAntes] = useState(aberto);
  const [animando, setAnimando] = useState(false);
  const [largura, setLargura] = useState<number | undefined>(lerLarguraSalva);
  const [arrastando, setArrastando] = useState(false);

  const containerRef = useRef<HTMLDivElement>(null);
  const asideRef = useRef<HTMLElement>(null);
  const arrastoRef = useRef<{
    pointerId: number;
    inicioX: number;
    larguraInicial: number;
    larguraContainer: number;
    moveu: boolean;
    ultimaLargura: number;
  }>(undefined);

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

  // Enquanto arrasta o divisor, evita seleção acidental de texto na conversa ou
  // no PDF e mantém o cursor de redimensionamento mesmo fora da borda.
  useEffect(() => {
    if (!arrastando) return;
    const cursorAnterior = document.body.style.cursor;
    const selecaoAnterior = document.body.style.userSelect;
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";
    return () => {
      document.body.style.cursor = cursorAnterior;
      document.body.style.userSelect = selecaoAnterior;
    };
  }, [arrastando]);

  const aoTerminarTransicao = (e: TransitionEvent<HTMLElement>) => {
    if (e.target === e.currentTarget && e.propertyName === "width") concluir();
  };

  const restaurarLargura = useCallback(() => {
    setLargura(undefined);
    salvarLargura(undefined);
  }, []);

  const aoIniciarArrasto = (e: PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    const container = containerRef.current;
    const aside = asideRef.current;
    if (!container || !aside) return;

    e.preventDefault();
    e.currentTarget.setPointerCapture(e.pointerId);

    const larguraInicial = aside.getBoundingClientRect().width;
    arrastoRef.current = {
      pointerId: e.pointerId,
      inicioX: e.clientX,
      larguraInicial,
      larguraContainer: container.getBoundingClientRect().width,
      moveu: false,
      ultimaLargura: larguraInicial,
    };
    setAnimando(false);
    setArrastando(true);
  };

  const aoArrastar = (e: PointerEvent<HTMLDivElement>) => {
    const arrasto = arrastoRef.current;
    if (!arrasto || e.pointerId !== arrasto.pointerId) return;

    const delta = arrasto.inicioX - e.clientX;
    if (!arrasto.moveu && Math.abs(delta) < 2) return;
    arrasto.moveu = true;

    // Leitor preso à direita: arrastar para a esquerda aumenta a largura dele.
    const nova = limitarLargura(arrasto.larguraInicial + delta, arrasto.larguraContainer);
    arrasto.ultimaLargura = nova;
    setLargura(nova);
  };

  const aoEncerrarArrasto = (e: PointerEvent<HTMLDivElement>) => {
    const arrasto = arrastoRef.current;
    if (!arrasto || e.pointerId !== arrasto.pointerId) return;

    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
    if (arrasto.moveu) salvarLargura(arrasto.ultimaLargura);
    arrastoRef.current = undefined;
    setArrastando(false);
  };

  const aoTeclarNoDivisor = (e: KeyboardEvent<HTMLDivElement>) => {
    const container = containerRef.current;
    const aside = asideRef.current;
    if (!container || !aside) return;

    const larguraContainer = container.getBoundingClientRect().width;
    const atual = aside.getBoundingClientRect().width;
    const passo = e.shiftKey ? PASSO_TECLADO_GRANDE : PASSO_TECLADO;

    let nova: number | undefined;
    if (e.key === "ArrowLeft") nova = limitarLargura(atual + passo, larguraContainer);
    else if (e.key === "ArrowRight") nova = limitarLargura(atual - passo, larguraContainer);
    else if (e.key === "Home") nova = MIN_LEITOR;
    else if (e.key === "End") nova = limitarLargura(larguraContainer, larguraContainer);
    else if (e.key === "Enter") {
      e.preventDefault();
      restaurarLargura();
      return;
    } else return;

    e.preventDefault();
    setLargura(nova);
    salvarLargura(nova);
  };

  // A expressão usa `100cqw` (largura do `@container` externo), então funciona
  // igual no `<aside>` e no wrapper interno mesmo durante a animação `w-0 ↔ w`
  // e ao redimensionar a janela ou recolher a barra lateral.
  const estiloLargura = {
    "--largura-leitor":
      largura !== undefined
        ? `clamp(${MIN_LEITOR}px, ${largura}px, calc(100cqw - ${MIN_CONVERSA}px))`
        : "max(460px, calc(100cqw - 684px))",
  } as CSSProperties;

  return (
    <div ref={containerRef} className="@container relative flex h-full overflow-hidden">
      <div className="h-full min-w-0 flex-1">{children}</div>

      {aberto && (
        <div
          role="separator"
          tabIndex={0}
          aria-orientation="vertical"
          aria-label="Redimensionar leitor de documentos"
          aria-valuemin={MIN_LEITOR}
          aria-valuenow={largura}
          title="Arraste para redimensionar · clique duplo para restaurar"
          onPointerDown={aoIniciarArrasto}
          onPointerMove={aoArrastar}
          onPointerUp={aoEncerrarArrasto}
          onPointerCancel={aoEncerrarArrasto}
          onDoubleClick={restaurarLargura}
          onKeyDown={aoTeclarNoDivisor}
          className={cn(
            "group/divisor relative z-20 hidden w-0 shrink-0 cursor-col-resize touch-none select-none outline-none @min-[880px]:block",
            animando && "pointer-events-none opacity-0",
          )}
        >
          {/* Área de clique de 12 px centrada na borda para facilitar o arrasto. */}
          <span aria-hidden className="absolute inset-y-0 -left-1.5 w-3" />
          {/* Linha de destaque no hover, foco pelo teclado ou durante o arrasto. */}
          <span
            aria-hidden
            className={cn(
              "pointer-events-none absolute inset-y-0 -left-px w-[3px] transition-colors duration-150",
              arrastando
                ? "bg-primary"
                : "bg-transparent group-hover/divisor:bg-primary/45 group-focus-visible/divisor:bg-primary/70",
            )}
          />
          {/* Pega discreta no centro vertical para sinalizar que a borda é arrastável. */}
          <span
            aria-hidden
            className={cn(
              "pointer-events-none absolute top-1/2 left-0 h-8 w-[4px] -translate-x-1/2 -translate-y-1/2 rounded-full transition-colors duration-150",
              arrastando
                ? "bg-primary"
                : "bg-border group-hover/divisor:bg-primary group-focus-visible/divisor:bg-primary",
            )}
          />
        </div>
      )}

      <aside
        ref={asideRef}
        aria-label="Leitor de documentos"
        inert={!aberto}
        onTransitionEnd={aoTerminarTransicao}
        style={estiloLargura}
        className={cn(
          "absolute inset-y-0 right-0 z-10 shrink-0 overflow-hidden bg-background",
          "@min-[880px]:relative @min-[880px]:inset-auto @min-[880px]:z-auto",
          animando && !arrastando && "transition-[width] duration-300 ease-saida",
          aberto ? "w-full border-l @min-[880px]:w-[var(--largura-leitor)]" : "w-0",
        )}
      >
        <div className="absolute inset-y-0 right-0 w-[100cqw] @min-[880px]:w-[var(--largura-leitor)]">
          {mostrado && <VisualizadorDocumento estado={mostrado} />}
        </div>
      </aside>
    </div>
  );
};
