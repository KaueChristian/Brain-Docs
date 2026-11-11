import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronRight, MessageSquarePlus, Trash2 } from "lucide-react";
import { cn } from "cn";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import type { AuditMeta } from "@/types/audit";

/**
 * Uma auditoria na barra lateral: a pasta das conversas que consultam o mesmo
 * acervo. O clique no nome abre e fecha a pasta; dentro dela, "Nova conversa"
 * e as conversas, a mais recente primeiro. Excluir é o ícone que aparece ao
 * passar o cursor e pede confirmação ali mesmo, como no acervo.
 */
export const PastaAuditoria = ({
  audit,
  aberta,
  ativa,
  conversaAtiva,
  quando,
  onAlternar,
  onExcluir,
}: {
  audit: AuditMeta;
  /** A pasta mostra as conversas. */
  aberta: boolean;
  /** É a auditoria na tela. */
  ativa: boolean;
  /** Conversa na tela; ausente na conversa nova. */
  conversaAtiva?: string;
  /** "hoje", "10 nov"... */
  quando: string;
  onAlternar: () => void;
  onExcluir: () => void;
}) => {
  const [confirmando, setConfirmando] = useState(false);

  useEffect(() => {
    if (!confirmando) return;
    const aoTeclar = (e: KeyboardEvent) => e.key === "Escape" && setConfirmando(false);
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
  }, [confirmando]);

  const n = audit.conversas.length;
  const novaAtiva = ativa && !conversaAtiva;

  if (confirmando) {
    return (
      <div
        role="group"
        aria-label={`Confirmar exclusão de ${audit.name}`}
        className="mx-0.5 my-1 flex flex-col gap-1.5 rounded-sm border border-destructive/30 bg-destructive/10 px-3 py-2 animate-surgir"
      >
        <p className="truncate text-[13px] text-destructive" title={audit.name}>
          Excluir {audit.name}?
        </p>
        <p className="text-[11.5px] leading-snug text-muted-foreground">
          Apaga {n === 1 ? "a conversa" : `as ${n} conversas`} e a lista de documentos desta auditoria. Não dá para
          desfazer.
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
              onExcluir();
            }}
          >
            Excluir
          </Button>
        </div>
      </div>
    );
  }

  return (
    <Collapsible open={aberta} onOpenChange={onAlternar}>
      <div
        className={cn(
          "group/pasta relative flex items-center rounded-sm transition-colors duration-200 ease-saida",
          ativa && !aberta ? "bg-background" : "hover:bg-sidebar-accent",
        )}
      >
        {/* A régua verde marca a auditoria aberta quando a pasta está fechada;
            aberta, quem a leva é a conversa. */}
        <span
          aria-hidden
          className={cn(
            "absolute inset-y-0 left-0 w-0.5 origin-top bg-sidebar-primary",
            "transition-transform duration-500 ease-saida",
            ativa && !aberta ? "scale-y-100" : "scale-y-0",
          )}
        />
        <CollapsibleTrigger
          className={cn(
            "flex min-w-0 flex-1 cursor-pointer items-start gap-2 rounded-sm py-2 pr-2 pl-2 text-left outline-none",
            "focus-visible:ring-3 focus-visible:ring-sidebar-ring/30",
          )}
        >
          <ChevronRight
            aria-hidden
            strokeWidth={1.75}
            className={cn(
              "mt-[4px] size-3.5 shrink-0 text-muted-foreground transition-transform duration-200 ease-saida",
              aberta && "rotate-90",
            )}
          />
          <span className="flex min-w-0 flex-col gap-1">
            <span
              className={cn(
                "truncate text-[14.8px] leading-[22px] transition-colors duration-200",
                ativa ? "text-foreground" : "text-foreground/70 group-hover/pasta:text-foreground",
              )}
            >
              {audit.name}
            </span>
            <span className="rotulo tracking-[0.07em] text-muted-foreground">
              {String(audit.docs).padStart(2, "0")} docs · {String(n).padStart(2, "0")}{" "}
              {n === 1 ? "conversa" : "conversas"} · {quando}
            </span>
          </span>
        </CollapsibleTrigger>

        <Button
          variant="ghost"
          size="icon-xs"
          onClick={() => setConfirmando(true)}
          title="Excluir auditoria"
          aria-label={`Excluir auditoria ${audit.name}`}
          className={cn(
            "mr-1.5 shrink-0 opacity-0 transition-opacity duration-150",
            "group-hover/pasta:opacity-100 focus-visible:opacity-100",
            "hover:bg-destructive/10 hover:text-destructive",
          )}
        >
          <Trash2 />
        </Button>
      </div>

      <CollapsibleContent>
        <ul
          aria-label={`Conversas de ${audit.name}`}
          className="mt-0.5 mb-1.5 ml-[15px] flex flex-col border-l border-sidebar-border pl-1.5 animate-surgir"
        >
          <li>
            <ItemConversa to={`/app/${audit.id}`} ativo={novaAtiva}>
              <MessageSquarePlus aria-hidden strokeWidth={1.75} className="size-3.5 shrink-0" />
              Nova conversa
            </ItemConversa>
          </li>
          {audit.conversas.map((c) => (
            <li key={c.id}>
              <ItemConversa to={`/app/${audit.id}/${c.id}`} ativo={ativa && conversaAtiva === c.id} titulo={c.titulo}>
                <span className="truncate">{c.titulo}</span>
              </ItemConversa>
            </li>
          ))}
        </ul>
      </CollapsibleContent>
    </Collapsible>
  );
};

const ItemConversa = ({
  to,
  ativo,
  titulo,
  children,
}: {
  to: string;
  ativo: boolean;
  titulo?: string;
  children: React.ReactNode;
}) => (
  <Link
    to={to}
    title={titulo}
    aria-current={ativo ? "page" : undefined}
    className={cn(
      "relative flex h-[30px] items-center gap-2 rounded-sm px-2.5 text-[13.6px] outline-none",
      "transition-colors duration-200 ease-saida focus-visible:ring-3 focus-visible:ring-sidebar-ring/30",
      ativo ? "bg-background text-foreground" : "text-foreground/65 hover:bg-sidebar-accent hover:text-foreground",
    )}
  >
    <span
      aria-hidden
      className={cn(
        "absolute inset-y-1 left-0 w-0.5 origin-top bg-sidebar-primary transition-transform duration-500 ease-saida",
        ativo ? "scale-y-100" : "scale-y-0",
      )}
    />
    {children}
  </Link>
);
