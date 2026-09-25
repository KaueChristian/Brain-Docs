import { Link } from "react-router-dom";
import { ArrowRight, PanelLeftOpen, SquarePen } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Marca } from "@/components/ui/marca";
import { useAuditsResumed } from "@/context/AuditsResumedContext";
import { useSidebar } from "@/context/SidebarContext";
import { NewAuditDialog } from "./NewAuditDialog";

/** O que o sistema garante, dito uma vez, na tela de entrada. */
const GARANTIAS = [
  "modelos via Ollama, nesta máquina",
  "nenhum documento sai do computador",
  "evidências com arquivo e página",
];

export const NoCurrentAudit = () => {
  const { auditsResumed } = useAuditsResumed();
  const { aberta, alternar } = useSidebar();

  const recentes = [...auditsResumed]
    .sort((a, b) => b.date.getTime() - a.date.getTime())
    .slice(0, 3);

  return (
    <div className="relative h-full w-full overflow-y-auto">
      {!aberta && (
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={alternar}
          title="Mostrar barra lateral (Ctrl+B)"
          aria-label="Mostrar barra lateral"
          className="absolute left-4 top-3 animate-surgir"
        >
          <PanelLeftOpen />
        </Button>
      )}

      <div className="mx-auto flex min-h-full max-w-xl flex-col justify-center px-6 py-8">
        <Marca className="size-12 rounded-[15px] animate-surgir" />

        <h1
          className="mt-6 font-serif text-[2.65rem] leading-[1.05] tracking-[-0.025em] animate-surgir"
          style={{ animationDelay: "70ms" }}
        >
          Auditoria documental,
          <br />
          <span className="italic text-theme">com a fonte citada.</span>
        </h1>
        <p
          className="mt-4 text-[15.5px] leading-relaxed text-grafite animate-surgir"
          style={{ animationDelay: "140ms" }}
        >
          Pergunte sobre contratos, editais e normas. O parecer indica o que
          está escrito no documento, o que foi deduzido e quando o acervo não
          sustenta uma resposta.
        </p>

        <div className="mt-7 animate-surgir" style={{ animationDelay: "210ms" }}>
          <NewAuditDialog
            trigger={
              <Button size="lg" className="h-11 gap-2 px-4 text-[15px]">
                <SquarePen />
                Nova auditoria
              </Button>
            }
          />
        </div>

        {recentes.length > 0 && (
          <section className="mt-9 animate-surgir" style={{ animationDelay: "280ms" }}>
            <h2 className="text-details mb-2.5">continuar de onde parou</h2>
            <ul className="flex flex-col divide-y divide-fio rounded-xl border border-fio bg-white/60">
              {recentes.map((a) => (
                <li key={a.id}>
                  <Link
                    to={`/app/${a.id}`}
                    className="
                      group flex items-center gap-3 px-4 py-2.5 outline-none
                      transition-colors duration-150 first:rounded-t-xl last:rounded-b-xl
                      hover:bg-white focus-visible:ring-3 focus-visible:ring-theme/30
                    "
                  >
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[14.5px] font-medium">{a.name}</span>
                      <span className="font-mono text-[11px] text-grafite">
                        {a.docs} {a.docs === 1 ? "documento importado" : "documentos importados"}
                      </span>
                    </span>
                    <ArrowRight className="size-4 text-grafite transition-transform duration-200 ease-saida group-hover:translate-x-0.5 group-hover:text-theme" />
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        )}

        <ul
          className="mt-8 flex flex-wrap gap-x-5 gap-y-2 border-t border-fio pt-4 animate-surgir"
          style={{ animationDelay: "350ms" }}
        >
          {GARANTIAS.map((g) => (
            <li key={g} className="flex items-center gap-2 font-mono text-[11px] text-grafite">
              <span aria-hidden className="size-1 rounded-full bg-theme" />
              {g}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
};
