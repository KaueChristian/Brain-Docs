import { Link } from "react-router-dom";
import { ArrowRight, PanelLeftOpen, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Marca } from "@/components/Marca";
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
          className="absolute top-4 left-4 animate-surgir"
        >
          <PanelLeftOpen />
        </Button>
      )}

      <div className="mx-auto flex min-h-full max-w-xl flex-col justify-center px-6 py-8">
        <Marca className="size-12 animate-surgir" />

        <h1
          className="mt-6 font-heading text-[56px] leading-[0.98] font-medium tracking-[-0.015em] animate-surgir"
          style={{ animationDelay: "70ms" }}
        >
          Auditoria documental,
          <br />
          <span className="text-primary italic">com a fonte citada.</span>
        </h1>
        <p
          className="mt-5 text-[17px] leading-relaxed text-muted-foreground animate-surgir"
          style={{ animationDelay: "140ms" }}
        >
          Pergunte sobre contratos, editais e normas. O parecer indica o que está escrito no documento,
          o que foi deduzido e quando o acervo não sustenta uma resposta.
        </p>

        <div className="mt-8 animate-surgir" style={{ animationDelay: "210ms" }}>
          <NewAuditDialog
            trigger={
              <Button variant="brand" size="xl">
                <Plus />
                Nova auditoria
              </Button>
            }
          />
        </div>

        {recentes.length > 0 && (
          <section className="mt-10 animate-surgir" style={{ animationDelay: "280ms" }}>
            <h2 className="rotulo mb-3 tracking-[0.19em] text-muted-foreground">Continuar de onde parou</h2>
            <Card className="gap-0 py-0">
              <ul className="flex flex-col divide-y">
                {recentes.map((a) => (
                  <li key={a.id}>
                    <Link
                      to={`/app/${a.id}`}
                      className="group flex items-center gap-3 px-5 py-3 outline-none transition-colors duration-150 first:rounded-t-lg last:rounded-b-lg hover:bg-accent/60 focus-visible:ring-3 focus-visible:ring-ring/30"
                    >
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-base">{a.name}</span>
                        <span className="rotulo tracking-[0.08em] text-muted-foreground">
                          {String(a.docs).padStart(2, "0")}{" "}
                          {a.docs === 1 ? "documento importado" : "documentos importados"}
                        </span>
                      </span>
                      <ArrowRight className="size-4 text-muted-foreground transition-[transform,color] duration-200 ease-saida group-hover:translate-x-0.5 group-hover:text-primary" />
                    </Link>
                  </li>
                ))}
              </ul>
            </Card>
          </section>
        )}

        <ul
          className="mt-9 flex flex-wrap gap-x-6 gap-y-2 border-t pt-4 animate-surgir"
          style={{ animationDelay: "350ms" }}
        >
          {GARANTIAS.map((g) => (
            <li key={g} className="rotulo flex items-center gap-2 tracking-[0.08em] text-muted-foreground">
              <span aria-hidden className="size-1 rounded-full bg-primary" />
              {g}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
};
