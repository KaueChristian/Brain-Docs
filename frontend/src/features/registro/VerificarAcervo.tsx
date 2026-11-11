import { useEffect, useRef, useState, type ReactNode } from "react";
import { AlertTriangle, RotateCcw } from "lucide-react";
import { cn } from "cn";
import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Pontos, Tickmark } from "@/features/home/TrilhaAuditoria";
import { formatarTempo } from "@/features/home/trilha";
import {
  API_BASE_URL,
  apiService,
  DossieAdulteradoError,
  type Dossie,
  type RelatorioDeterminismo,
} from "@/services/apiService";
import { dataEHora, desfechoDa, diaMes, mudancaNasFontes } from "./registro";
import { compararPareceres, type Pedaco, type SecaoComparada } from "./texto";

/**
 * Verificar se o acervo mudou: refaz a consulta com os documentos de hoje
 * (`acervo_atual`) e compara com o que foi lido e respondido no registro. Não
 * altera o registro. Registro que não confere não é comparado (409 no backend).
 */
export const VerificarAcervo = ({
  dossie,
  onOpenChange,
}: {
  dossie?: Dossie;
  onOpenChange: (aberto: boolean) => void;
}) => (
  <Dialog open={!!dossie} onOpenChange={onOpenChange}>
    <DialogContent
      showCloseButton={false}
      className="flex max-h-[calc(100vh-2rem)] flex-col gap-0 p-0 sm:max-w-[640px]"
    >
      {dossie && <ConteudoVerificacao key={dossie.query_id} dossie={dossie} />}
    </DialogContent>
  </Dialog>
);

type Fase =
  | { tipo: "inicio" }
  | { tipo: "rodando" }
  | { tipo: "pronto"; relatorio: RelatorioDeterminismo }
  | { tipo: "recusada" }
  | { tipo: "erro"; mensagem: string };

const ConteudoVerificacao = ({ dossie }: { dossie: Dossie }) => {
  const [fase, setFase] = useState<Fase>(dossie.integridade_ok ? { tipo: "inicio" } : { tipo: "recusada" });
  const montado = useRef(true);

  useEffect(() => {
    montado.current = true;
    return () => {
      montado.current = false;
    };
  }, []);

  const verificar = async () => {
    setFase({ tipo: "rodando" });
    try {
      const relatorio = await apiService.reexecutarConsulta(dossie.query_id, "acervo_atual");
      if (montado.current) setFase({ tipo: "pronto", relatorio });
    } catch (erro) {
      if (!montado.current) return;
      if (erro instanceof DossieAdulteradoError) setFase({ tipo: "recusada" });
      else
        setFase({
          tipo: "erro",
          mensagem:
            erro instanceof TypeError
              ? `O backend não respondeu em ${API_BASE_URL}. Confira se o servidor está rodando e tente de novo.`
              : (erro as Error).message,
        });
    }
  };

  const bloqueado = fase.tipo === "recusada" || fase.tipo === "rodando";

  return (
    <>
      <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto px-7 pt-[26px] pb-5">
        <header className="flex flex-col gap-1.5">
          <span className="rotulo tracking-[0.16em] text-primary">Consulta de {dataEHora(dossie.timestamp_iso)}</span>
          <DialogTitle className="text-[32px] leading-[1.1] tracking-[-0.01em]">Verificar se o acervo mudou</DialogTitle>
          <DialogDescription className="text-[14.5px] leading-[1.55]">
            Refaz a busca com os documentos de hoje e compara com o que foi lido e respondido nesta consulta.
          </DialogDescription>
        </header>

        <p className="border-l-2 border-border pl-3.5 text-[15.5px] leading-[1.6]">{dossie.pergunta_original}</p>

        {/* `shrink-0`: na coluna rolável, um item com altura mínima encolhia até
            ela e o resultado transbordava por cima do texto de baixo. */}
        <div aria-live="polite" className="flex min-h-[300px] shrink-0 flex-col">
          {fase.tipo === "inicio" && (
            <div className="flex flex-1 items-center justify-center rounded-lg border border-dashed border-input px-8 text-center">
              <p className="max-w-sm text-[14px] leading-normal text-muted-foreground">
                A verificação refaz a busca e a redação do parecer: leva o tempo de uma consulta.
              </p>
            </div>
          )}

          {fase.tipo === "rodando" && (
            <div className="flex flex-1 items-center justify-center gap-3 rounded-lg border border-dashed border-input">
              <Pontos />
              <span className="rotulo tracking-[0.1em] text-muted-foreground">Consultando o acervo de hoje…</span>
            </div>
          )}

          {fase.tipo === "pronto" && <Resultado dossie={dossie} relatorio={fase.relatorio} />}

          {fase.tipo === "recusada" && (
            <Alerta titulo="Verificação indisponível">
              O registro desta consulta não confere com o código gravado. Não faz sentido comparar o acervo de hoje com
              um registro que pode ter sido alterado.
            </Alerta>
          )}

          {fase.tipo === "erro" && <Alerta titulo="Não foi possível verificar">{fase.mensagem}</Alerta>}
        </div>

        <p className="text-[12.5px] leading-normal text-muted-foreground">
          A verificação mostra se o parecer ainda se sustenta nos documentos de hoje. Ela não diz se o parecer está
          correto: isso continua dependendo da sua leitura da evidência.
        </p>
      </div>

      <footer className="flex items-center justify-end gap-2.5 border-t px-7 pt-[18px] pb-[22px]">
        <span className="flex-1 text-[12.5px] leading-snug text-muted-foreground">
          O registro da consulta não é alterado.
        </span>
        <DialogClose render={<Button variant="outline" className="h-[34px] px-4 text-[15px] font-normal" />}>
          Fechar
        </DialogClose>
        <Button
          type="button"
          onClick={verificar}
          disabled={bloqueado}
          className="h-[34px] px-4 text-[15px] font-normal"
        >
          <RotateCcw />
          Verificar agora
        </Button>
      </footer>
    </>
  );
};

const Alerta = ({ titulo, children }: { titulo: string; children: ReactNode }) => (
  <div
    role="alert"
    className="flex flex-col gap-2.5 rounded-lg border border-destructive/30 bg-destructive/10 px-[18px] py-4 animate-surgir"
  >
    <div className="flex items-center gap-2.5">
      <AlertTriangle aria-hidden className="size-[18px] shrink-0 text-destructive" />
      <span className="text-[15px] font-semibold text-destructive">{titulo}</span>
    </div>
    <p className="text-[15px] leading-[1.55] text-foreground/80">{children}</p>
  </div>
);

const Termo = ({ children }: { children: ReactNode }) => (
  <dt className="rotulo tracking-[0.1em] text-muted-foreground">{children}</dt>
);

const Valor = ({ children }: { children: ReactNode }) => <dd className="text-[14px] leading-normal">{children}</dd>;

const Resultado = ({ dossie, relatorio }: { dossie: Dossie; relatorio: RelatorioDeterminismo }) => {
  const desfecho = desfechoDa(relatorio);
  const tabular = dossie.destination === "TABULAR";
  const tempo = formatarTempo(relatorio.tempo_reexecucao_ms);
  const fontes = mudancaNasFontes(relatorio, dossie);
  const textoLido = tabular
    ? "Não se aplica: cálculo sobre as planilhas"
    : relatorio.prompt_identico
      ? "Idêntico ao registrado"
      : "Diferente do registrado";

  if (desfecho === "igual") {
    return (
      <div className="flex flex-col gap-3.5 rounded-lg border border-primary/35 bg-primary/[0.04] px-[18px] py-4 animate-surgir">
        <Cabecalho tom="ok" titulo="Nada mudou" tempo={tempo} />
        <p className="text-[15px] leading-[1.55]">
          {tabular
            ? "Com as planilhas de hoje, o sistema refez o cálculo e chegou ao mesmo resultado."
            : "Com os documentos de hoje, o sistema leu os mesmos trechos e chegou ao mesmo parecer."}
        </p>
        <dl className="grid grid-cols-[150px_minmax(0,1fr)] items-baseline gap-x-3.5 gap-y-2.5 border-t pt-3.5">
          <Termo>Documentos lidos</Termo>
          <Valor>{fontes}</Valor>
          <Termo>Texto lido</Termo>
          <Valor>{textoLido}</Valor>
          <Termo>Parecer</Termo>
          <Valor>Idêntico ao registrado</Valor>
        </dl>
      </div>
    );
  }

  const acervo = desfecho === "acervo_mudou";
  const sistema = desfecho === "sistema_mudou";
  const pareceresDiferentes = !relatorio.respostas_identicas;
  const comparacao = compararPareceres(relatorio.resposta_original, relatorio.resposta_reexecutada);
  const frase = sistema
    ? "Este parecer foi registrado antes da atualização que passou a conferir cada trecho citado contra os documentos. Refeito hoje, ele sai no formato novo: a diferença vem do sistema, não necessariamente do acervo. Leia as duas versões antes de seguir usando o parecer antigo como evidência."
    : acervo
    ? pareceresDiferentes
      ? "Com os documentos de hoje, o sistema chegou a um parecer diferente do registrado. Revise antes de seguir usando o parecer antigo como evidência."
      : "Com os documentos de hoje, o texto lido mudou, mas o sistema chegou ao mesmo parecer."
    : tabular
      ? "Com as mesmas planilhas, o sistema redigiu um resultado diferente do registrado. Leia as duas versões antes de seguir usando o antigo como evidência."
      : "Com os mesmos documentos e o mesmo texto lido, o sistema redigiu um parecer diferente do registrado. Leia as duas versões antes de seguir usando o parecer antigo como evidência.";

  return (
    <div className="flex flex-col gap-3.5 rounded-lg border border-achado/40 bg-achado/5 px-[18px] py-4 animate-surgir">
      <Cabecalho
        tom="aviso"
        titulo={sistema ? "O sistema mudou" : acervo ? "O acervo mudou" : "O parecer mudou"}
        tempo={tempo}
      />
      <p className="text-[15px] leading-[1.55]">{frase}</p>

      {pareceresDiferentes &&
        (comparacao.soFormatacao ? (
          <p className="text-[14px] leading-normal text-muted-foreground">
            A diferença está só na formatação (espaços e quebras de linha): o texto das duas versões é o mesmo.
          </p>
        ) : (
          <LadoALado
            secoes={comparacao.secoes}
            rotuloAntes={`Registrado em ${diaMes(dossie.timestamp_iso)}`}
            rotuloDepois={acervo ? "Com o acervo de hoje" : sistema ? "Refeito pelo sistema de hoje" : "Refeito hoje"}
          />
        ))}

      <dl className="grid grid-cols-[150px_minmax(0,1fr)] items-baseline gap-x-3.5 gap-y-2.5 border-t pt-3.5">
        <Termo>Documentos lidos</Termo>
        <Valor>{fontes}</Valor>
        <Termo>Texto lido</Termo>
        <Valor>{textoLido}</Valor>
        {!pareceresDiferentes && (
          <>
            <Termo>Parecer</Termo>
            <Valor>Idêntico ao registrado</Valor>
          </>
        )}
      </dl>
    </div>
  );
};

const Cabecalho = ({ tom, titulo, tempo }: { tom: "ok" | "aviso"; titulo: string; tempo: string }) => (
  <div className="flex items-center gap-2.5">
    {tom === "ok" ? (
      <Tickmark className="size-[18px]" />
    ) : (
      <span aria-hidden className="grid w-[18px] place-items-center">
        <span className="size-[7px] rounded-full bg-achado" />
      </span>
    )}
    <span
      className={cn(
        "rotulo flex-1 font-medium tracking-[0.16em]",
        tom === "ok" ? "text-primary" : "text-achado",
      )}
    >
      {titulo}
    </span>
    <span className="rotulo tabular-nums tracking-[0.06em] text-muted-foreground">{tempo}</span>
  </div>
);

/**
 * O parecer registrado e o refeito, lado a lado: só as seções que mudaram, com
 * o que mudou realçado. Uma seção que ficou igual não aparece — mostrar dois
 * textos idênticos sob "o parecer mudou" faria procurar uma diferença que não
 * está ali.
 */
const LadoALado = ({
  secoes,
  rotuloAntes,
  rotuloDepois,
}: {
  secoes: SecaoComparada[];
  rotuloAntes: string;
  rotuloDepois: string;
}) => (
  <div className="grid grid-cols-2 gap-3">
    <Versao rotulo={rotuloAntes} secoes={secoes.map((s) => ({ titulo: s.titulo, pedacos: s.antes }))} />
    <Versao rotulo={rotuloDepois} secoes={secoes.map((s) => ({ titulo: s.titulo, pedacos: s.depois }))} />
  </div>
);

const Versao = ({ rotulo, secoes }: { rotulo: string; secoes: { titulo?: string; pedacos: Pedaco[] }[] }) => (
  <div className="flex min-w-0 flex-col gap-1.5">
    <span className="rotulo tracking-[0.14em] text-muted-foreground">{rotulo}</span>
    <div className="flex max-h-[240px] flex-col gap-2.5 overflow-y-auto rounded-md border bg-card px-3 py-2.5">
      {secoes.map((s, i) => (
        <div key={i} className="flex flex-col gap-1">
          {s.titulo && <span className="rotulo tracking-[0.12em] text-muted-foreground">{s.titulo}</span>}
          <p className="text-[14px] leading-[1.55] break-words">
            {s.pedacos.length === 0 ? (
              <span className="text-muted-foreground italic">(seção ausente)</span>
            ) : (
              s.pedacos.map((p, j) => (
                <span key={j}>
                  {j > 0 && " "}
                  {p.diferente ? <span className="bg-achado/[0.18]">{p.texto}</span> : p.texto}
                </span>
              ))
            )}
          </p>
        </div>
      ))}
    </div>
  </div>
);
