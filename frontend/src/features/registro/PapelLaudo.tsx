import { Children, type ReactNode } from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { cn } from "cn";
import type { Dossie } from "@/services/apiService";
import {
  dataEHora,
  documentosExaminados,
  numeroConsulta,
  registradoEm,
  temposPorEtapa,
  trechosDeDocumentos,
  contarLeitura,
} from "./registro";
import { separarSecoes } from "./texto";

/**
 * O laudo da consulta: o registro em formato de papel de trabalho, para anexar.
 * Fala com auditor — pergunta, procedimento, documentos examinados, conclusão
 * e integridade —; os dados técnicos ficam num anexo para revisão
 * especializada. A mesma folha aparece na tela e é a que vira PDF (`impressao`
 * tira a moldura e a sombra, que no papel não fazem sentido).
 */
export const PapelLaudo = ({
  dossie,
  auditoria,
  responsavel,
  areaAtuacao,
  impressao = false,
}: {
  dossie: Dossie;
  auditoria?: string;
  responsavel: string;
  areaAtuacao?: string;
  impressao?: boolean;
}) => {
  const numero = numeroConsulta(dossie.query_id);
  const tabular = dossie.destination === "TABULAR";
  const documentos = documentosExaminados(dossie);

  return (
    <article
      className={cn(
        "flex flex-col gap-[30px] text-foreground",
        impressao
          ? "bg-transparent"
          : "rounded-xs border bg-card px-14 pt-[52px] pb-11 shadow-[0_1px_3px_rgba(0,0,0,0.08)]",
      )}
    >
      <header className="flex flex-col gap-2.5 border-b-2 border-primary pb-[22px] break-inside-avoid">
        <span className="rotulo tracking-[0.18em] text-primary">Brain-Docs · papel de trabalho</span>
        <h1 className="font-heading text-[40px] leading-[1.05] font-medium tracking-[-0.01em]">
          {tabular ? "Consulta às planilhas" : "Consulta ao acervo documental"}
        </h1>
        <dl className="mt-1.5 grid grid-cols-[110px_minmax(0,1fr)] items-baseline gap-x-3.5 gap-y-1.5">
          <Termo>Auditoria</Termo>
          <dd className="text-[14.5px]">{auditoria ?? "—"}</dd>
          <Termo>Responsável</Termo>
          <dd className="text-[14.5px]">{responsavel}</dd>
          {areaAtuacao && (
            <>
              <Termo>Atuação</Termo>
              <dd className="text-[14.5px]">{areaAtuacao}</dd>
            </>
          )}
          <Termo>Consulta</Termo>
          <dd className="text-[14.5px]">
            {registradoEm(dossie.timestamp_iso)} · nº {numero}
          </dd>
        </dl>
      </header>

      <Secao titulo="1 · Pergunta">
        <p className="border-l-2 border-border pl-3.5 text-base leading-[1.6] whitespace-pre-wrap">
          {dossie.pergunta_original}
        </p>
      </Secao>

      <Secao titulo="2 · Procedimento">
        <p className="text-[15px] leading-[1.65]">
          <Procedimento dossie={dossie} />
        </p>
      </Secao>

      <Secao titulo="3 · Documentos examinados" quebravel>
        {documentos.length > 0 ? (
          <>
            <table className="w-full border-collapse text-sm leading-normal">
              <thead>
                <tr className="border-b">
                  <th className="rotulo pb-2 text-left font-medium text-muted-foreground">Documento</th>
                  <th className="rotulo pb-2 text-left font-medium text-muted-foreground">Páginas</th>
                  <th className="rotulo pb-2 text-right font-medium text-muted-foreground">Trechos</th>
                </tr>
              </thead>
              <tbody>
                {documentos.map((d) => (
                  <tr key={d.nome} className="border-b border-border/60 break-inside-avoid">
                    <td className="py-[9px] pr-3 font-mono text-[12.5px] break-all">{d.nome}</td>
                    <td className="py-[9px] pr-3 font-mono text-[12.5px]">{d.paginas}</td>
                    <td className="py-[9px] text-right font-mono text-[12.5px]">{d.trechos}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="text-[12.5px] leading-normal text-muted-foreground">
              A página indica onde cada trecho começa; um trecho pode seguir pelas páginas seguintes.
            </p>
          </>
        ) : (
          <p className="text-[15px] leading-[1.65]">
            {tabular
              ? "Nenhum documento do acervo: a resposta veio do cálculo sobre as planilhas carregadas."
              : "Nenhum documento: a busca não encontrou trecho relevante no acervo."}
          </p>
        )}
      </Secao>

      <Secao titulo="4 · Conclusão do sistema" quebravel gap="gap-3">
        <Conclusao resposta={dossie.resposta} />
        <p className="rounded-md border border-achado/40 bg-achado/5 px-3.5 py-2.5 text-[13px] leading-[1.55] break-inside-avoid">
          {tabular
            ? "Resultado calculado por inteligência artificial. Confira o cálculo contra a planilha original antes de usá-lo como evidência."
            : "Parecer gerado por inteligência artificial. Confira a base normativa contra o documento original antes de usá-lo como evidência."}
        </p>
      </Secao>

      <Secao titulo="5 · Integridade do registro">
        {dossie.integridade_ok ? (
          <p className="text-[15px] leading-[1.65]">
            Na emissão deste laudo, o registro da consulta está <strong className="font-semibold">íntegro</strong>:
            não foi alterado desde que foi gravado.
          </p>
        ) : (
          <p className="rounded-md border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-[15px] leading-[1.6]">
            Na emissão deste laudo, o registro da consulta <strong className="font-semibold">não confere</strong> com o
            código gravado: foi alterado depois de gravado, ou é anterior ao código de verificação atual. Não use este
            laudo como evidência sem conferir a consulta de novo.
          </p>
        )}
        <div className="flex flex-col gap-1.5 rounded-md border bg-background px-3.5 py-3">
          <span className="rotulo tracking-[0.14em] text-muted-foreground">Código de verificação (SHA-256)</span>
          <span className="font-mono text-xs leading-[1.55] break-all">{dossie.dossie_sha256 || "não gravado"}</span>
        </div>
        <p className="text-[12.5px] leading-[1.55] text-muted-foreground">
          Guarde este código fora do sistema, no papel de trabalho ou em um e-mail. Se o registro for alterado depois,
          o código deixará de conferir. Ele acusa a alteração; não indica quem a fez.
        </p>
      </Secao>

      <section className="flex flex-col gap-3 border-t border-dashed pt-[22px] break-inside-avoid">
        <h2 className="rotulo font-medium tracking-[0.16em] text-muted-foreground">
          Anexo técnico · para revisão especializada
        </h2>
        <dl className="grid grid-cols-[150px_minmax(0,1fr)] items-baseline gap-x-3.5 gap-y-2">
          <Termo>Modelo de linguagem</Termo>
          <DadoTecnico className="break-all">
            {dossie.parametros.llm_model} · digest {dossie.parametros.llm_digest || "não registrado"}
          </DadoTecnico>
          <Termo>Modelo de busca</Termo>
          <DadoTecnico>{dossie.parametros.embedding_model}</DadoTecnico>
          <Termo>Parâmetros</Termo>
          <DadoTecnico>
            temperatura {numeroBr(dossie.parametros.temperature, 1)} · janela de contexto{" "}
            {numeroBr(dossie.parametros.num_ctx)} · teto de resposta {numeroBr(dossie.parametros.num_predict)}
          </DadoTecnico>
          <Termo>Prompt entregue</Termo>
          <DadoTecnico className="break-all">
            {dossie.system_prompt
              ? `SHA-256 ${dossie.parametros.system_prompt_sha256} · ${numeroBr(dossie.system_prompt.length)} caracteres`
              : "nenhum: o modelo de síntese não foi chamado"}
          </DadoTecnico>
          <Termo>Tempos</Termo>
          <DadoTecnico>{temposPorEtapa(dossie)}</DadoTecnico>
        </dl>
      </section>

      <footer className="rotulo flex justify-between border-t pt-3.5 tracking-[0.14em] text-muted-foreground">
        <span>Brain-Docs · execução local</span>
        <span>
          Consulta {numero} · {dataEHora(dossie.timestamp_iso)}
        </span>
      </footer>
    </article>
  );
};

const Termo = ({ children }: { children: ReactNode }) => (
  <dt className="rotulo tracking-[0.1em] text-muted-foreground">{children}</dt>
);

const DadoTecnico = ({ className, children }: { className?: string; children: ReactNode }) => (
  <dd className={cn("min-w-0 font-mono text-[11.5px] leading-[1.55]", className)}>{children}</dd>
);

const Secao = ({
  titulo,
  quebravel = false,
  gap = "gap-2.5",
  children,
}: {
  titulo: string;
  /** Seção longa: pode seguir para a página seguinte no PDF. */
  quebravel?: boolean;
  gap?: string;
  children: ReactNode;
}) => (
  <section className={cn("flex flex-col", gap, !quebravel && "break-inside-avoid")}>
    <h2 className="rotulo font-medium tracking-[0.16em] text-primary break-after-avoid">{titulo}</h2>
    {children}
  </section>
);

const numeroBr = (n: number, casas = 0) =>
  n.toLocaleString("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas });

const Destaque = ({ children }: { children: ReactNode }) => <strong className="font-semibold">{children}</strong>;

/** O caminho que a consulta seguiu, em prosa — a rota sem o nome técnico. */
const Procedimento = ({ dossie }: { dossie: Dossie }) => {
  const local = "O parecer foi redigido por um modelo de linguagem que roda localmente: nenhum dado saiu da máquina.";
  const corte = dossie.foi_cortada ? " O parecer atingiu o limite de tamanho e foi interrompido." : "";
  const leu = contarLeitura(dossie).trechos > 0;

  if (dossie.destination === "TABULAR") {
    return (
      <>
        O sistema classificou a pergunta como cálculo sobre planilha e executou o cálculo sobre as planilhas
        carregadas neste computador. O resultado foi redigido por um modelo de linguagem que roda localmente: nenhum
        dado saiu da máquina.{corte}
      </>
    );
  }

  if (dossie.destination === "HYBRID") {
    return (
      <>
        O sistema classificou a pergunta como cruzamento entre documentos e planilhas, reformulou-a para a busca,
        consultou o acervo deste computador e executou o cálculo sobre as planilhas carregadas.{" "}
        {leu ? (
          <>
            Foram lidos <Destaque>{trechosDeDocumentos(dossie)}</Destaque>.
          </>
        ) : (
          "Nenhum trecho do acervo foi encontrado."
        )}{" "}
        {local}
        {corte}
      </>
    );
  }

  if (!leu) {
    return (
      <>
        O sistema classificou a pergunta como documental, reformulou-a para a busca e consultou o acervo deste
        computador. Nenhum trecho relevante foi encontrado, e o sistema se absteve sem chamar o modelo de linguagem.
      </>
    );
  }

  return (
    <>
      O sistema classificou a pergunta como documental, reformulou-a para a busca e consultou o acervo deste
      computador. Foram lidos <Destaque>{trechosDeDocumentos(dossie)}</Destaque>. {local}
      {corte}
    </>
  );
};

const RE_REFERENCIA = /([\w\-.]+\.(?:pdf|txt|csv|json)(?:\s*\|\s*P[áa]ginas?:?\s*\d+(?:\s*[-–]\s*\d+)?)?)/gi;

/** Arquivo e página em mono, como no parecer da tela: são referências a conferir. */
const comReferencias = (children: ReactNode): ReactNode =>
  Children.map(children, (filho) => {
    if (typeof filho !== "string") return filho;
    return filho.split(RE_REFERENCIA).map((parte, i) =>
      i % 2 === 1 ? (
        <span key={i} className="font-mono text-[0.84em] font-medium">
          {parte}
        </span>
      ) : (
        parte
      ),
    );
  });

/** O parecer no laudo: corpo de leitura, sem as etiquetas interativas da tela. */
const COMPONENTES: Components = {
  h1: ({ children }) => <h3 className="rotulo mt-2 font-medium tracking-[0.14em] text-muted-foreground">{children}</h3>,
  h2: ({ children }) => <h3 className="rotulo mt-2 font-medium tracking-[0.14em] text-muted-foreground">{children}</h3>,
  h3: ({ children }) => <h3 className="rotulo mt-2 font-medium tracking-[0.14em] text-muted-foreground">{children}</h3>,
  p: ({ children }) => <p className="text-[15px] leading-[1.65]">{comReferencias(children)}</p>,
  ul: ({ children }) => (
    <ul className="flex flex-col gap-2 [&>li]:border-l-2 [&>li]:border-primary/40 [&>li]:pl-3.5">{children}</ul>
  ),
  ol: ({ children }) => <ol className="flex list-decimal flex-col gap-2 pl-6">{children}</ol>,
  li: ({ children }) => <li className="text-[14.5px] leading-[1.6] break-inside-avoid">{comReferencias(children)}</li>,
  blockquote: ({ children }) => (
    <blockquote className="border-l-2 border-primary/40 pl-3.5 text-[14.5px] leading-[1.6] text-foreground/80 italic [&_p]:text-[14.5px] [&_p]:leading-[1.6]">
      {children}
    </blockquote>
  ),
  strong: ({ children }) => <strong className="font-semibold">{comReferencias(children)}</strong>,
  em: ({ children }) => <em className="italic">{children}</em>,
  code: ({ children }) => <code className="font-mono text-[0.84em]">{children}</code>,
  table: ({ children }) => <table className="w-full border-collapse text-sm">{children}</table>,
  th: ({ children }) => <th className="rotulo border-b pb-2 text-left font-medium text-muted-foreground">{children}</th>,
  td: ({ children }) => <td className="border-b border-border/60 py-2 pr-3 align-top">{children}</td>,
  hr: () => <hr className="border-border" />,
  a: ({ children }) => <span className="underline">{children}</span>,
};

/** Dentro da citação o fio já está no bloco: listas e parágrafos vão sem moldura. */
const COMPONENTES_CITACAO: Components = {
  ...COMPONENTES,
  p: ({ children }) => <p className="text-[14.5px] leading-[1.6]">{comReferencias(children)}</p>,
  ul: ({ children }) => <ul className="flex flex-col gap-2">{children}</ul>,
  li: ({ children }) => <li className="text-[14.5px] leading-[1.6]">{comReferencias(children)}</li>,
  blockquote: ({ children }) => <blockquote>{children}</blockquote>,
};

const PLUGINS = [remarkGfm];

const MarkdownLaudo = ({ texto, citacao = false }: { texto: string; citacao?: boolean }) => (
  <div className={cn("flex flex-col", citacao ? "gap-2" : "gap-3")}>
    <Markdown remarkPlugins={PLUGINS} components={citacao ? COMPONENTES_CITACAO : COMPONENTES}>
      {texto}
    </Markdown>
  </div>
);

/** As linhas da Relação de Evidências ("CONTRATO_045_2024.pdf - Página 2"), sem marcador de lista. */
const linhasDeEvidencia = (markdown?: string) =>
  (markdown ?? "")
    .split(/\r?\n/)
    // Só `*` e crase: `_` é parte de nome de arquivo (CONTRATO_045_2024.pdf).
    .map((l) => l.replace(/^\s*(?:[-*+]|\d+\.)\s+/, "").replace(/[*`]/g, "").trim())
    .filter(Boolean);

/**
 * A conclusão do sistema: o Parecer; a Base Normativa como citação, encabeçada
 * pelas referências da Relação de Evidências (arquivo e página citados); e os
 * Desvios Materiais. Sem as etiquetas das seções. Resposta sem as seções
 * (agente Pandas, abstenção) entra inteira.
 */
const Conclusao = ({ resposta }: { resposta: string }) => {
  const secoes = separarSecoes(resposta);
  const parecer = secoes?.get("parecer");
  const base = secoes?.get("base normativa");
  const desvios = secoes?.get("desvios materiais");
  const evidencias = linhasDeEvidencia(secoes?.get("relação de evidências"));

  if (!parecer && !base && !desvios) return <MarkdownLaudo texto={resposta} />;

  return (
    <>
      {parecer && <MarkdownLaudo texto={parecer} />}
      {base && (
        <div className="flex flex-col gap-1.5 border-l-2 border-primary/40 pl-3.5 break-inside-avoid">
          {evidencias.map((linha, i) => (
            <span key={i} className="font-mono text-xs font-medium">
              {linha}
            </span>
          ))}
          <div className="text-foreground/80 italic">
            <MarkdownLaudo texto={base} citacao />
          </div>
        </div>
      )}
      {desvios && <MarkdownLaudo texto={desvios} />}
    </>
  );
};
