import { Marca } from "@/components/ui/marca";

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
  <div className="flex-1 flex flex-col items-center justify-center py-2 text-center">
    <Marca className="size-11 rounded-[14px] animate-surgir" />

    <h2
      className="mt-5 font-serif text-[2.05rem] leading-[1.15] tracking-[-0.02em] animate-surgir"
      style={{ animationDelay: "70ms" }}
    >
      Por onde começa esta auditoria?
    </h2>
    <p
      className="mt-3 max-w-md text-[15px] leading-relaxed text-grafite animate-surgir"
      style={{ animationDelay: "140ms" }}
    >
      Pergunte sobre contratos, editais e normas do acervo. Cada parecer indica
      o arquivo e a página de onde saiu, para você conferir na fonte.
    </p>

    <ul className="mt-7 grid w-full max-w-2xl grid-cols-1 gap-2.5 text-left sm:grid-cols-2">
      {SUGESTOES.map((s, i) => (
        <li key={s.rotulo} className="animate-surgir" style={{ animationDelay: `${220 + i * 60}ms` }}>
          <button
            type="button"
            onClick={() => onEscolher(s.pergunta)}
            className="
              group flex h-full w-full flex-col gap-1.5 rounded-xl border border-fio bg-white/60
              px-4 py-3.5 text-left outline-none cursor-pointer
              transition-[background-color,border-color,box-shadow,transform] duration-200 ease-saida
              hover:-translate-y-0.5 hover:border-theme/35 hover:bg-white hover:shadow-folha
              focus-visible:ring-3 focus-visible:ring-theme/30
            "
          >
            <span className="text-details transition-colors group-hover:text-theme">{s.rotulo}</span>
            <span className="text-[14px] leading-snug text-tinta">{s.pergunta}</span>
          </button>
        </li>
      ))}
    </ul>
  </div>
);
