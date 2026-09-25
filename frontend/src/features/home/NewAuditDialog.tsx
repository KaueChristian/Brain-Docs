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
          <label className="flex flex-col gap-1.5">
            <span className="text-details">nome da auditoria</span>
            <input
              type="text"
              name="new-audit-name"
              autoFocus
              autoComplete="off"
              placeholder="Ex.: Contrato 045/2024 — vigência"
              aria-invalid={!!erro}
              onChange={() => erro && setErro(undefined)}
              className="
                rounded-lg border border-fio bg-papel px-3 py-2.5 w-full text-[15px]
                outline-none transition-[border-color,box-shadow] duration-150
                placeholder:text-grafite/70
                focus:border-theme/60 focus:ring-4 focus:ring-theme/10
                aria-invalid:border-erro/60 aria-invalid:ring-4 aria-invalid:ring-erro/10
              "
            />
            {erro && (
              <span role="alert" className="text-xs text-erro animate-surgir">
                {erro}
              </span>
            )}
          </label>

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
