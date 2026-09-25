import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";

/** Tempo que o cursor precisa ficar parado sobre o termo até a explicação abrir. */
export const TOOLTIP_DELAY = 500;

const MARGEM = 8;
const LARGURA_MAX = 320;

interface Posicao {
  left: number;
  top: number;
  acima: boolean;
}

/**
 * Explicação sob demanda para um termo do parecer.
 *
 * Escrito à mão em vez de usar o Tooltip do @base-ui/react porque naquela
 * versão o balão não abre no hover nesta composição (verificado no app: o
 * cursor chega ao gatilho, o componente monta, e nada acontece). São poucas
 * linhas e dão controle exato sobre o atraso pedido, a posição e o teclado.
 *
 * O gatilho é um `<span>` inline — ele vive dentro do texto do parecer, não é
 * um botão — mas recebe `tabIndex` para que a explicação, que é a única pista
 * do peso probatório de cada bloco, também seja alcançável por teclado.
 */
export const Tooltip = ({
  content,
  children,
}: {
  content: ReactNode;
  children: ReactNode;
}) => {
  const [posicao, setPosicao] = useState<Posicao>();
  const gatilhoRef = useRef<HTMLSpanElement>(null);
  const timerRef = useRef<number>(undefined);
  const id = useId();

  const calcular = useCallback(() => {
    const alvo = gatilhoRef.current;
    if (!alvo) return;

    const r = alvo.getBoundingClientRect();
    const acima = r.top > 120;
    setPosicao({
      left: Math.min(Math.max(MARGEM, r.left), window.innerWidth - LARGURA_MAX - MARGEM),
      top: acima ? r.top - MARGEM : r.bottom + MARGEM,
      acima,
    });
  }, []);

  const abrir = useCallback(
    (atraso: number) => {
      window.clearTimeout(timerRef.current);
      timerRef.current = window.setTimeout(calcular, atraso);
    },
    [calcular],
  );

  const fechar = useCallback(() => {
    window.clearTimeout(timerRef.current);
    setPosicao(undefined);
  }, []);

  useEffect(() => () => window.clearTimeout(timerRef.current), []);

  useEffect(() => {
    if (!posicao) return;
    // Rolar a conversa move o gatilho: fecha em vez de deixar o balão órfão.
    const aoRolar = () => fechar();
    const aoTeclar = (e: KeyboardEvent) => e.key === "Escape" && fechar();
    window.addEventListener("scroll", aoRolar, true);
    window.addEventListener("keydown", aoTeclar);
    return () => {
      window.removeEventListener("scroll", aoRolar, true);
      window.removeEventListener("keydown", aoTeclar);
    };
  }, [posicao, fechar]);

  return (
    <>
      <span
        ref={gatilhoRef}
        tabIndex={0}
        aria-describedby={posicao ? id : undefined}
        onPointerEnter={() => abrir(TOOLTIP_DELAY)}
        onPointerLeave={fechar}
        onFocus={() => abrir(0)}
        onBlur={fechar}
        className="cursor-help rounded-xs outline-none focus-visible:ring-2 focus-visible:ring-theme/40"
      >
        {children}
      </span>

      {posicao &&
        createPortal(
          <div
            id={id}
            role="tooltip"
            style={{
              left: posicao.left,
              top: posicao.top,
              maxWidth: LARGURA_MAX,
              transform: posicao.acima ? "translateY(-100%)" : undefined,
            }}
            className="
              fixed z-50 rounded-lg bg-tinta text-papel px-3 py-2
              text-xs leading-snug font-sans font-normal normal-case tracking-normal shadow-lg pointer-events-none
              animate-tooltip motion-reduce:animate-none
            "
          >
            {content}
          </div>,
          document.body,
        )}
    </>
  );
};
