import type { ReactNode } from "react";
import { X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import type { ItemImportacao } from "./useImportacao";

/**
 * Um arquivo da fila de importação. Esperando: só o nome e a saída da fila.
 * Indexando: a barra de progresso e o cancelamento, que descarta o que já tinha
 * entrado no índice.
 */
export const ImportacaoEmCurso = ({
  item,
  icone,
  onCancelar,
}: {
  item: ItemImportacao;
  icone: ReactNode;
  onCancelar: () => void;
}) => {
  const esperando = item.estado === "esperando";
  const cancelando = item.estado === "cancelando";

  return (
    <div
      aria-live="polite"
      className="flex flex-col gap-2 rounded-sm border border-dashed bg-background/60 px-3 py-2.5"
    >
      <div className="flex items-center gap-2.5">
        {icone}
        <span className="min-w-0 flex-1 truncate text-[13.1px]" title={item.nome}>
          {item.nome}
        </span>
        {esperando && <span className="rotulo shrink-0 text-muted-foreground">na fila</span>}
      </div>

      {esperando ? (
        <div className="flex justify-end">
          <BotaoCancelar
            onClick={onCancelar}
            titulo={`Tirar ${item.nome} da fila`}
            rotulo="Tirar da fila"
          />
        </div>
      ) : (
        <div className="flex items-center gap-2.5">
          <Progress
            value={null}
            aria-label={cancelando ? `Cancelando ${item.nome}` : `Indexando ${item.nome}`}
            className="flex-1 flex-nowrap gap-0"
            indicatorClassName="w-2/5 animate-indeterminado"
          />
          <span className="rotulo text-muted-foreground">{cancelando ? "cancelando" : "indexando"}</span>
          <BotaoCancelar
            onClick={onCancelar}
            disabled={cancelando}
            titulo="Cancelar a importação e descartar o que já foi indexado"
            rotulo="Cancelar"
          />
        </div>
      )}
    </div>
  );
};

const BotaoCancelar = ({
  onClick,
  disabled,
  titulo,
  rotulo,
}: {
  onClick: () => void;
  disabled?: boolean;
  titulo: string;
  rotulo: string;
}) => (
  <Button
    variant="ghost"
    size="xs"
    disabled={disabled}
    onClick={onClick}
    title={titulo}
    className="-mr-1.5 h-5 px-1.5 text-[12px] hover:bg-destructive/10 hover:text-destructive"
  >
    <X />
    {rotulo}
  </Button>
);
