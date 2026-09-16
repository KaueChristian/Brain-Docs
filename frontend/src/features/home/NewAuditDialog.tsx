import { useState, type ReactElement } from "react";
import {
  Dialog,
  DialogContent,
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
  const {auditsResumed, setAuditsResumed} = useAuditsResumed();
  const {setCurrentAudit} = useCurrentAudit();
  
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    setLoading(true);
    
    e.preventDefault();

    const formData = new FormData(e.currentTarget);
    const name = formData.get("new-audit-name");

    if (!name || typeof name !== "string") {
      alert("name pls");
      setLoading(false);
      return;
    }

    const newAudit = await createNewAudit(name);    
    if (newAudit) {
      setAuditsResumed([...auditsResumed, newAudit.meta]);
      setCurrentAudit(newAudit);
    }

    setLoading(false);
    setOpen(false);
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={trigger} />

      <DialogContent className="bg-neutral-200">
        <form onSubmit={handleSubmit} className="flex flex-col gap-2 pt-8">
          <input
            type="text"
            name="new-audit-name"
            placeholder="Nova Auditoria"
            className="rounded border px-2 py-1 w-full border-neutral-400 bg-neutral-100"
          />

          <Button type="submit" disabled={loading}>
            Criar
          </Button>
        </form>
      </DialogContent>
    </Dialog>
  );
};