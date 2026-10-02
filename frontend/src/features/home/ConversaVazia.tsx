import { Marca } from "@/components/Marca";
import { Button } from "@/components/ui/button";

/**
 * Perguntas de partida. Cada uma exercita uma coisa que o sistema faz de
 * forma diferente de um chat genérico: citar arquivo e página, e apontar
 * norma citada que não existe no acervo.
 */
const SUGESTOES = [
  {
    rotulo: "prazos e vigência",
    pergunta: "Qual é o prazo de vigência do contrato e em que condições ele pode ser prorrogado?",
  },
  {
    rotulo: "obrigações",
    pergunta: "Quais são as obrigações da contratada previstas no contrato?",
  },
  {
    rotulo: "normas citadas",
    pergunta: "Quais normas o edital cita, e todas elas constam no acervo?",
  },
  {
    rotulo: "penalidades",
    pergunta: "Quais penalidades estão previstas para o descumprimento do contrato?",
  },
];

export const ConversaVazia = ({ onEscolher }: { onEscolher: (pergunta: string) => void }) => (
  <div className="flex flex-1 flex-col items-center justify-center py-2 text-center">
    <Marca className="size-11 animate-surgir" />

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
      Pergunte sobre contratos, editais e normas do acervo. Cada parecer indica o arquivo e a página
      de onde saiu, para você conferir na fonte.
    </p>

    <ul className="mt-8 grid w-full grid-cols-1 gap-3 text-left sm:grid-cols-2">
      {SUGESTOES.map((s, i) => (
        <li key={s.rotulo} className="animate-surgir" style={{ animationDelay: `${220 + i * 60}ms` }}>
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
