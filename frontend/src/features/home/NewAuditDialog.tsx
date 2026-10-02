import { useState, type ReactElement } from "react";
import { useNavigate } from "react-router-dom";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuditsResumed } from "@/context/AuditsResumedContext";
import { useCurrentAudit } from "@/context/CurrentAuditContext";
import { createNewAudit } from "@/utils/CreateNewAudit";

interface NewAuditDialogProps {
  trigger: ReactElement;
}

export const NewAuditDialog = ({
  trigger,
}: NewAuditDialogProps) => {
  const {setAuditsResumed} = useAuditsResumed();
  const {setCurrentAudit} = useCurrentAudit();
  const navigate = useNavigate();

  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [erro, setErro] = useState<string>();

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();

    const formData = new FormData(e.currentTarget);
    const name = String(formData.get("new-audit-name") ?? "").trim();

    if (!name) {
      setErro("Dê um nome à auditoria para encontrá-la depois na lista.");
      return;
    }

    setLoading(true);
    try {
      const newAudit = await createNewAudit(name);
      setAuditsResumed((atuais) => [...atuais, newAudit.meta]);
      setCurrentAudit(newAudit);
      // Sem navegar, a URL continuava apontando para a auditoria anterior, e
      // clicar nela na lista não recarregava nada (mesma rota).
      navigate(`/app/${newAudit.meta.id}`);
      setOpen(false);
    } catch (err: unknown) {
      setErro(`Não foi possível criar a auditoria: ${(err as Error).message}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(aberto) => {
        setOpen(aberto);
        setErro(undefined);
      }}
    >
      <DialogTrigger render={trigger} />

      <DialogContent>
        <DialogHeader>
          <DialogTitle>Nova auditoria</DialogTitle>
          <DialogDescription>
            Cada auditoria guarda a própria conversa e a lista de documentos
            importados. Use um nome que identifique o objeto auditado.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <div className="flex flex-col gap-2">
            <Label
              htmlFor="new-audit-name"
              className="rotulo text-[10px] leading-[1.4] font-medium tracking-[0.16em] text-muted-foreground"
            >
              Nome da auditoria
            </Label>
            <Input
              id="new-audit-name"
              type="text"
              name="new-audit-name"
              autoFocus
              autoComplete="off"
              placeholder="Ex.: Contrato 045/2024 — vigência"
              aria-invalid={!!erro}
              onChange={() => erro && setErro(undefined)}
              className="h-11 rounded-lg bg-card px-3 text-base shadow-none placeholder:text-muted-foreground/80 focus-visible:border-primary/60 focus-visible:ring-primary/15 md:text-base"
            />
            {erro && (
              <p role="alert" className="text-sm text-destructive animate-surgir">
                {erro}
              </p>
            )}
          </div>

          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
              Cancelar
            </Button>
            <Button type="submit" disabled={loading}>
              {loading ? "Criando…" : "Criar auditoria"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
};
