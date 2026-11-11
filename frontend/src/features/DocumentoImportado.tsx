import { useEffect, useState, type ReactNode } from "react";
import { Trash2 } from "lucide-react";
import { cn } from "cn";
import { Button } from "@/components/ui/button";
import type { AuditDoc } from "@/types/audit";

/**
 * Item do "Acervo da auditoria". O clique no corpo abre o documento no leitor
 * (só PDF tem leitor; os demais não são clicáveis); remover é o ícone que
 * aparece ao passar o cursor e pede confirmação ali mesmo — remover apaga o
 * documento do acervo inteiro (e de todas as auditorias), não só desta lista.
 */
export const DocumentoImportado = ({
  doc,
  icone,
  rotulo,
  removendo,
  aberto = false,
  onAbrir,
  onRemover,
}: {
  doc: AuditDoc;
  icone: ReactNode;
  /** "12 p" para PDF com páginas; a extensão nos demais. */
  rotulo: string;
  removendo: boolean;
  /** É o documento que está no leitor. */
  aberto?: boolean;
  /** Ausente: o tipo do arquivo não tem leitor (planilha, TXT). */
  onAbrir?: () => void;
  onRemover: () => void;
}) => {
  const [confirmando, setConfirmando] = useState(false);

  useEffect(() => {
    if (!confirmando) return;
    const aoTeclar = (e: KeyboardEvent) => e.key === "Escape" && setConfirmando(false);
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
  }, [confirmando]);

  if (removendo) {
    return (
      <div
        aria-live="polite"
        className="flex h-[38px] w-full items-center gap-2.5 rounded-sm border border-dashed bg-background/60 px-3"
      >
        {icone}
        <span className="min-w-0 flex-1 truncate text-[13.1px] text-muted-foreground">{doc.name}</span>
        <span className="rotulo shrink-0 text-muted-foreground">removendo</span>
      </div>
    );
  }

  if (confirmando) {
    return (
      <div
        role="group"
        aria-label={`Confirmar remoção de ${doc.name}`}
        className="flex flex-col gap-1.5 rounded-sm border border-destructive/30 bg-destructive/10 px-3 py-2 animate-surgir"
      >
        <p className="truncate text-[13px] text-destructive" title={doc.name}>
          Remover {doc.name}?
        </p>
        <p className="text-[11.5px] leading-snug text-muted-foreground">
          Apaga o arquivo do acervo e de todas as auditorias. A busca deixa de usá-lo.
        </p>
        <div className="flex justify-end gap-1">
          <Button size="xs" variant="ghost" onClick={() => setConfirmando(false)} autoFocus>
            Cancelar
          </Button>
          <Button
            size="xs"
            variant="destructive"
            onClick={() => {
              setConfirmando(false);
              onRemover();
            }}
          >
            Remover
          </Button>
        </div>
      </div>
    );
  }

  const conteudo = (
    <>
      {icone}
      <span className="min-w-0 flex-1 truncate text-[13.1px]">{doc.name}</span>
      <span
        className={cn(
          "rotulo shrink-0 tracking-[0.06em] text-muted-foreground transition-opacity duration-150",
          doc.paginas && "normal-case",
          "group-hover/doc:opacity-0 group-focus-within/doc:opacity-0",
        )}
      >
        {rotulo}
      </span>
    </>
  );
  const forma = "flex h-[38px] w-full items-center gap-2.5 rounded-sm border bg-background px-3 text-left";

  return (
    <div className="group/doc relative">
      {onAbrir ? (
        <button
          type="button"
          title={`${doc.name} — abrir no leitor`}
          aria-pressed={aberto}
          onClick={onAbrir}
          className={cn(
            forma,
            "cursor-pointer outline-none transition-[background-color,border-color] duration-200 ease-saida",
            "hover:border-primary/40 hover:bg-card focus-visible:ring-3 focus-visible:ring-sidebar-ring/30",
            aberto && "border-primary/50 bg-card",
          )}
        >
          {conteudo}
        </button>
      ) : (
        <div title={`${doc.name} — sem leitor para este tipo de arquivo (só PDF)`} className={forma}>
          {conteudo}
        </div>
      )}
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => setConfirmando(true)}
        title={`Remover ${doc.name}`}
        aria-label={`Remover ${doc.name}`}
        className={cn(
          "absolute top-1/2 right-1.5 size-6 -translate-y-1/2",
          "opacity-0 transition-opacity duration-150 group-hover/doc:opacity-100 focus-visible:opacity-100",
          "hover:bg-destructive/10 hover:text-destructive",
        )}
      >
        <Trash2 />
      </Button>
    </div>
  );
};
