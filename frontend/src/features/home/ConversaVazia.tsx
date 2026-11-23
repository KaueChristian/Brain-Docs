import { Marca } from "@/components/Marca";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { obterInfoArea, usePreferencias } from "@/context/preferenciasContext";

/**
 * Perguntas de partida adaptadas à área de atuação configurada no Perfil do
 * Auditor (`preferenciasContext.ts`). Cada sugestão exercita recursos próprios
 * do Brain-Docs (citação conferida, vigência, completude, reconciliação ou
 * ceticismo ativo).
 */
export const ConversaVazia = ({ onEscolher }: { onEscolher: (pergunta: string) => void }) => {
  const { perfilAuditor } = usePreferencias();
  const area = obterInfoArea(perfilAuditor.areaAtuacao);

  return (
    <div className="flex flex-1 flex-col items-center justify-center py-2 text-center">
      <Marca className="size-11 animate-surgir" />

      {perfilAuditor.areaAtuacao !== "geral" && (
        <Badge
          variant="outline"
          className="rotulo mt-3 border-primary/35 bg-[color-mix(in_oklab,var(--primary)_6%,var(--card))] px-2.5 py-0.5 text-[10px] tracking-[0.14em] text-primary animate-surgir"
        >
          {area.rotulo}
        </Badge>
      )}

      <h2
        className="mt-5 font-heading text-[42px] leading-[1.05] font-medium tracking-[-0.01em] animate-surgir"
        style={{ animationDelay: "70ms" }}
      >
        Por onde começa esta auditoria?
      </h2>
      <p
        className="mt-3 max-w-md text-base leading-relaxed text-muted-foreground animate-surgir"
        style={{ animationDelay: "140ms" }}
      >
        {area.subtitulo}
      </p>

      <ul className="mt-8 grid w-full grid-cols-1 gap-3 text-left sm:grid-cols-2">
        {area.sugestoes.map((s, i) => (
          <li key={`${area.id}-${s.rotulo}`} className="animate-surgir" style={{ animationDelay: `${220 + i * 60}ms` }}>
            <Button
              type="button"
              variant="outline"
              onClick={() => onEscolher(s.pergunta)}
              className="group h-full w-full flex-col items-start justify-start gap-2 whitespace-normal px-4 py-3.5 text-left hover:-translate-y-0.5 hover:border-primary/40 hover:bg-card hover:shadow-sm active:translate-y-0"
            >
              <span className="rotulo tracking-[0.16em] text-muted-foreground transition-colors duration-200 group-hover:text-primary">
                {s.rotulo}
              </span>
              <span className="text-[15px] leading-snug font-normal text-foreground">{s.pergunta}</span>
            </Button>
          </li>
        ))}
      </ul>
    </div>
  );
};
