import { useState } from "react";
import { AlertTriangle, Check, Copy, FileText } from "lucide-react";
import { Marca } from "@/components/ui/marca";
import { useTextoSuave } from "@/hooks/useTextoSuave";
import type { AuditMessage, FonteConsultada } from "@/types/audit";
import { AnswerMarkdown, CARET_SENTINEL } from "./AnswerMarkdown";
import { TrilhaResumo, TrilhaViva } from "./TrilhaAuditoria";
import type { EtapaViva } from "./trilha";

export const MensagemUsuario = ({ content }: { content: string }) => (
  <div className="flex justify-end animate-surgir">
    <p
      className="
        max-w-[82%] rounded-2xl rounded-br-md bg-razao-2 px-4 py-2.5
        text-[15px] leading-relaxed whitespace-pre-wrap break-words
      "
    >
      {content}
    </p>
  </div>
);

/** Moldura das respostas do sistema: a marca à esquerda, o conteúdo ao lado. */
const Resposta = ({
  children,
  ...props
}: React.ComponentProps<"article">) => (
  <article className="group/resposta flex gap-4 animate-surgir" {...props}>
    <Marca className="size-7 rounded-[9px] mt-0.5" />
    <div className="flex-1 min-w-0 flex flex-col gap-3">{children}</div>
  </article>
);

export const MensagemParecer = ({
  mensagem,
  ultima,
}: {
  mensagem: AuditMessage;
  ultima: boolean;
}) => (
  <Resposta>
    {mensagem.trilha && mensagem.trilha.length > 0 && <TrilhaResumo trilha={mensagem.trilha} />}
    <AnswerMarkdown content={mensagem.content} />
    {mensagem.fontes && mensagem.fontes.length > 0 && (
      <FontesConsultadas fontes={mensagem.fontes} />
    )}
    <AcoesParecer texto={mensagem.content} fixas={ultima} />
  </Resposta>
);

export const MensagemErro = ({ content }: { content: string }) => (
  <div
    role="alert"
    className="ml-11 flex gap-3 rounded-xl border border-erro/20 bg-erro-soft px-4 py-3 animate-surgir"
  >
    <AlertTriangle className="size-4 shrink-0 text-erro mt-0.5" />
    <div className="min-w-0 text-sm">
      <p className="font-medium text-erro">Não foi possível emitir o parecer</p>
      <p className="mt-0.5 text-tinta/80 break-words">{content}</p>
    </div>
  </div>
);

export const MensagemAviso = ({ content }: { content: string }) => (
  <p className="flex items-center gap-3 text-details animate-surgir">
    <span aria-hidden className="h-px flex-1 bg-fio" />
    {content}
    <span aria-hidden className="h-px flex-1 bg-fio" />
  </p>
);

/**
 * Resposta sendo produzida: a trilha ao vivo e, a partir do primeiro pedaço,
 * o parecer escrito com cursor. Entre o início da redação e o primeiro pedaço
 * (o modelo ainda lendo o contexto), linhas-fantasma ocupam o lugar do texto.
 */
export const RespostaEmConstrucao = ({
  trilha,
  texto,
}: {
  trilha: EtapaViva[];
  texto: string;
}) => {
  const visivel = useTextoSuave(texto);
  const redigindo = trilha[trilha.length - 1]?.etapa === "gerando";

  return (
    <Resposta aria-live="polite" aria-busy="true">
      <TrilhaViva trilha={trilha} compacta={!!texto} />
      {texto ? (
        <AnswerMarkdown content={visivel + CARET_SENTINEL} />
      ) : (
        redigindo && <LinhasFantasma />
      )}
    </Resposta>
  );
};

const LinhasFantasma = () => (
  <div aria-hidden className="flex flex-col gap-2.5 pt-1 animate-surgir">
    {["w-11/12", "w-full", "w-3/5"].map((largura, i) => (
      <span
        key={largura}
        className={`h-3 rounded-full linha-fantasma ${largura}`}
        style={{ animationDelay: `${i * 120}ms` }}
      />
    ))}
  </div>
);

/**
 * Os trechos que entraram no contexto do modelo, agrupados por arquivo. O
 * rótulo diz "consultado", não "citado": são o que o modelo leu, e a citação
 * de fato está na Relação de Evidências do próprio parecer.
 */
const FontesConsultadas = ({ fontes }: { fontes: FonteConsultada[] }) => {
  const porArquivo = new Map<string, Set<string>>();
  for (const f of fontes) {
    const paginas = porArquivo.get(f.arquivo) ?? new Set<string>();
    if (f.pagina !== null && f.pagina !== undefined && f.pagina !== "") {
      paginas.add(String(f.pagina));
    }
    porArquivo.set(f.arquivo, paginas);
  }

  const grupos = [...porArquivo.entries()];

  return (
    <div className="mt-1">
      <p className="text-details mb-2">
        contexto consultado · {fontes.length} {fontes.length === 1 ? "trecho" : "trechos"} de{" "}
        {grupos.length} {grupos.length === 1 ? "documento" : "documentos"}
      </p>
      <ul className="flex flex-wrap gap-1.5">
        {grupos.map(([arquivo, paginas]) => (
          <li
            key={arquivo}
            className="inline-flex max-w-full items-center gap-1.5 rounded-md border border-fio bg-white px-2 py-1 font-mono text-[11.5px]"
          >
            <FileText className="size-3.5 shrink-0 text-grafite" strokeWidth={1.75} />
            <span className="truncate">{arquivo}</span>
            {paginas.size > 0 && (
              <span className="shrink-0 text-grafite">
                p. {[...paginas].sort((a, b) => parseInt(a) - parseInt(b)).join(", ")}
              </span>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
};

/** Ações do parecer: aparecem ao passar o cursor, e sempre no mais recente. */
const AcoesParecer = ({ texto, fixas }: { texto: string; fixas: boolean }) => {
  const [copiado, setCopiado] = useState(false);

  const copiar = async () => {
    try {
      await navigator.clipboard.writeText(texto);
      setCopiado(true);
      window.setTimeout(() => setCopiado(false), 1600);
    } catch {
      // Sem acesso à área de transferência: o botão só não confirma.
    }
  };

  return (
    <div
      className={`
        -ml-2 flex items-center gap-1 transition-opacity duration-200
        group-hover/resposta:opacity-100 focus-within:opacity-100
        ${fixas ? "opacity-100" : "opacity-0"}
      `}
    >
      <button
        type="button"
        onClick={copiar}
        className="
          inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-[12px] text-grafite
          outline-none cursor-pointer transition-colors duration-150
          hover:bg-razao-2 hover:text-tinta focus-visible:ring-3 focus-visible:ring-theme/30
        "
      >
        {copiado ? (
          <Check className="size-3.5 text-theme animate-surgir" />
        ) : (
          <Copy className="size-3.5" />
        )}
        {copiado ? "Copiado" : "Copiar parecer"}
      </button>
    </div>
  );
};
