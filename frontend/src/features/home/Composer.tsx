import { type FormEvent, type KeyboardEvent, type RefObject } from "react";
import { Send, Square } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

/**
 * Campo da pergunta. É um `textarea` que cresce com o texto (`field-sizing:
 * content`, do próprio componente do shadcn): o rodapé antigo prometia "Shift +
 * Enter quebra linha", mas o campo era um `<input>` de uma linha só. Continua
 * editável enquanto o parecer é redigido — dá para escrever a próxima pergunta
 * durante a espera —, só não envia.
 */
export const Composer = ({
  value,
  onChange,
  onSubmit,
  onStop,
  isChatting,
  bloqueado,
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
  textareaRef: RefObject<HTMLTextAreaElement | null>;
}) => {
  const isInputEmpty = !value.trim();

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      onSubmit();
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    // Campo vazio: o botão continua com a aparência de ação, e o clique leva o
    // cursor para onde a pergunta deve ser escrita em vez de não fazer nada.
    if (isInputEmpty) {
      textareaRef.current?.focus();
      return;
    }
    onSubmit();
  };

  return (
    <div className="shrink-0 border-t bg-secondary">
      <form onSubmit={handleSubmit} className="mx-auto w-full max-w-[684px] px-9 pt-[18px] pb-[21px]">
        <div className="flex items-end gap-3.5">
          <Label htmlFor="pergunta" className="sr-only">
            Pergunta sobre o acervo
          </Label>
          <Textarea
            id="pergunta"
            ref={textareaRef}
            rows={1}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Digite sua consulta para a base vetorial..."
            className="max-h-[200px] min-h-[54px] min-w-0 flex-1 resize-none rounded-lg bg-card px-5 py-[13px] text-base leading-[1.6] shadow-none placeholder:text-muted-foreground/80 focus-visible:border-primary/60 focus-visible:ring-primary/15 md:text-base"
          />

          {isChatting ? (
            <Button
              key="parar"
              type="button"
              variant="brand"
              size="xl"
              onClick={onStop}
              aria-label="Parar a consulta"
              title="Parar a consulta"
              className="animate-aparecer"
            >
              {/* Anel girando: o parecer está sendo produzido. */}
              <span className="relative grid size-5 place-items-center">
                <span
                  aria-hidden
                  className="absolute inset-0 rounded-full border-2 border-primary/20 border-t-primary animate-giro"
                />
                <Square className="size-2.5 fill-current" />
              </span>
              Parar
            </Button>
          ) : (
            <Button
              key="enviar"
              type="submit"
              variant="brand"
              size="xl"
              disabled={bloqueado}
              title={bloqueado ? "Aguardando o parecer de outra auditoria" : "Enviar pergunta (Enter)"}
              className="group/enviar animate-aparecer text-[18px]"
            >
              <Send className="transition-transform duration-200 ease-saida group-hover/enviar:translate-x-0.5 group-hover/enviar:-translate-y-0.5" />
              Executar
            </Button>
          )}
        </div>

        <p className="rotulo mt-3 tracking-[0.1em] text-muted-foreground">
          Enter envia · Shift + Enter quebra linha · confira as fontes antes de usar o parecer
        </p>
      </form>
    </div>
  );
};
