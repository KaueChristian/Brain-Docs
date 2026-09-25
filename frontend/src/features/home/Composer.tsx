import {
  useLayoutEffect,
  type FormEvent,
  type KeyboardEvent,
  type RefObject,
} from "react";
import { ArrowUp, Cpu, Square } from "lucide-react";

const ALTURA_MAX = 200;

/**
 * Campo da pergunta. É um `textarea` que cresce com o texto: o rodapé antigo
 * prometia "Shift + Enter quebra linha", mas o campo era um `<input>` de uma
 * linha só. Continua editável enquanto o parecer é redigido — dá para
 * escrever a próxima pergunta durante a espera —, só não envia.
 */
export const Composer = ({
  value,
  onChange,
  onSubmit,
  onStop,
  isChatting,
  bloqueado,
  modelo,
  textareaRef,
}: {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onStop: () => void;
  /** Esta auditoria está esperando um parecer. */
  isChatting: boolean;
  /** Outra auditoria está esperando um parecer: o backend atende uma por vez. */
  bloqueado: boolean;
  /** Modelo informado pelo backend (`/api/status`). */
  modelo?: string;
  textareaRef: RefObject<HTMLTextAreaElement | null>;
}) => {
  const isInputEmpty = !value.trim();

  useLayoutEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, ALTURA_MAX)}px`;
  }, [value, textareaRef]);

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      onSubmit();
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    onSubmit();
  };

  return (
    <div className="shrink-0 px-5 pb-4 pt-1">
      <form
        onSubmit={handleSubmit}
        className="
          mx-auto max-w-[46rem] rounded-2xl border border-fio bg-white shadow-folha
          transition-[border-color,box-shadow] duration-200
          focus-within:border-theme/45 focus-within:shadow-[0_0_0_4px_rgb(11_107_79/0.09),0_8px_24px_-12px_rgb(22_32_27/0.18)]
        "
      >
        <label htmlFor="pergunta" className="sr-only">
          Pergunta sobre o acervo
        </label>
        <textarea
          id="pergunta"
          ref={textareaRef}
          rows={1}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Pergunte sobre o acervo desta auditoria…"
          className="
            block w-full resize-none bg-transparent px-4 pt-3.5 pb-1 text-[15px] leading-relaxed
            outline-none placeholder:text-grafite/70
          "
          style={{ maxHeight: ALTURA_MAX }}
        />

        <div className="flex items-center gap-2 px-3 pb-2.5 pt-1">
          <span className="inline-flex items-center gap-1.5 pl-1 font-mono text-[11px] text-grafite">
            <Cpu className="size-3.5" strokeWidth={1.75} />
            {modelo ?? "modelo local"} · execução local
          </span>

          {isChatting ? (
            <button
              type="button"
              onClick={onStop}
              aria-label="Parar a consulta"
              title="Parar a consulta"
              className="
                relative ml-auto grid size-9 place-items-center rounded-full bg-tinta text-papel
                outline-none cursor-pointer transition-transform duration-150 active:scale-95
                focus-visible:ring-3 focus-visible:ring-theme/40 animate-surgir
              "
            >
              {/* Anel girando: o parecer está sendo produzido. */}
              <span
                aria-hidden
                className="absolute -inset-[3px] rounded-full border-2 border-theme/15 border-t-theme animate-giro"
              />
              <Square className="size-3 fill-current" />
            </button>
          ) : (
            <button
              type="submit"
              disabled={isInputEmpty || bloqueado}
              aria-label="Enviar pergunta"
              title={bloqueado ? "Aguardando o parecer de outra auditoria" : "Enviar pergunta"}
              className="
                ml-auto grid size-9 place-items-center rounded-full bg-theme text-white
                outline-none cursor-pointer transition-[background-color,transform] duration-150
                hover:bg-theme-forte active:scale-95 focus-visible:ring-3 focus-visible:ring-theme/40
                disabled:cursor-not-allowed disabled:bg-razao-2 disabled:text-grafite/60 disabled:active:scale-100
              "
            >
              <ArrowUp className="size-[18px]" strokeWidth={2.25} />
            </button>
          )}
        </div>
      </form>

      <p className="mt-2 text-center text-[11.5px] text-grafite">
        <Tecla>Enter</Tecla> envia · <Tecla>Shift + Enter</Tecla> quebra linha · confira as
        evidências citadas antes de usar o parecer
      </p>
    </div>
  );
};

const Tecla = ({ children }: { children: string }) => (
  <kbd className="rounded border border-fio bg-white px-1 py-px font-mono text-[10.5px] text-tinta/80">
    {children}
  </kbd>
);
