import { Button } from "@/components/ui/button";
import { NewAuditDialog } from "./NewAuditDialog";

export const NoCurrentAudit = () => {
  return (
    <div className="grid w-full place-items-center h-full">
      <div className="
        flex flex-col gap-6 justify-center items-center
        bg-neutral-200 p-12 rounded-lg border border-neutral-400
      ">
        Crie uma nova auditoria
        <NewAuditDialog trigger={<Button>Nova Auditoria</Button>} />
      </div>
    </div>
  );
};
