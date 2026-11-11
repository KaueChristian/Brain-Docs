import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, FileText, RotateCcw, ScrollText } from "lucide-react";
import { cn } from "cn";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { useCurrentAudit } from "@/context/CurrentAuditContext";
import { Pontos, Tickmark } from "@/features/home/TrilhaAuditoria";
import type { Dossie } from "@/services/apiService";
import type { Audit, AuditMessage } from "@/types/audit";
import { auditService } from "@/services/auditService";
import { IconeSelo } from "./Selo";
import { LaudoDialog } from "./LaudoDialog";
import { VerificarAcervo } from "./VerificarAcervo";
import {
  consultasDaAuditoria,
  detalheDaConsulta,
  lerRegistro,
  numeroConsulta,
  quandoCurto,
  tempoDaConsulta,
  type ConsultaDaAuditoria,
  type EstadoRegistro,
} from "./registro";

/**
 * Registro de consultas da auditoria aberta: o que foi perguntado, o que o
 * sistema leu para responder e se cada registro ainda confere. Daqui saem o
 * laudo e a verificação do acervo de cada consulta.
 */
export const RegistroConsultas = () => {
  const { currentAudit } = useCurrentAudit();
  const [aberto, setAberto] = useState(false);

  return (
    <Dialog open={aberto} onOpenChange={setAberto}>
      <DialogTrigger
        render={
          <Button
            variant="ghost"
            size="icon-sm"
            title="Registro de consultas"
            aria-label="Registro de consultas"
            disabled={!currentAudit}
          />
        }
      >
        <ScrollText />
      </DialogTrigger>

      <DialogContent
        showCloseButton={false}
        className="top-14 flex max-h-[calc(100vh-7rem)] translate-y-0 flex-col gap-0 p-0 pt-[26px] sm:max-w-[760px]"
      >
        {aberto && currentAudit && <ConteudoRegistro audit={currentAudit} />}
      </DialogContent>
    </Dialog>
  );
};

type Filtro = "todas" | "integras" | "ruins";

const FILTROS: { valor: Filtro; rotulo: string }[] = [
  { valor: "todas", rotulo: "Todas" },
  { valor: "integras", rotulo: "Íntegras" },
  { valor: "ruins", rotulo: "Não conferem" },
];

const ruim = (e?: EstadoRegistro) => e?.tipo === "nao_confere" || e?.tipo === "nao_encontrado";

const plural = (n: number, um: string, varios: string) => `${n} ${n === 1 ? um : varios}`;

const ConteudoRegistro = ({ audit }: { audit: Audit }) => {
  // Todas as conversas da auditoria, não só a aberta: o registro é da
  // auditoria. A conversa aberta entra como está na tela (pode ter uma consulta
  // recém-terminada); as demais, como estão no disco. A mais recente primeiro.
  const [outras, setOutras] = useState<Map<string, AuditMessage[]>>();
  useEffect(() => {
    let ativo = true;
    auditService.todasAsMensagens(audit.meta.id).then((porConversa) => {
      if (ativo) setOutras(porConversa);
    });
    return () => {
      ativo = false;
    };
  }, [audit.meta.id, audit.meta.conversas]);

  const consultas = useMemo(() => {
    if (!outras) return consultasDaAuditoria(audit.contents);
    return audit.meta.conversas.flatMap((c) =>
      consultasDaAuditoria(c.id === audit.conversaId ? audit.contents : (outras.get(c.id) ?? [])),
    );
  }, [outras, audit.meta.conversas, audit.conversaId, audit.contents]);
  // Relido a cada abertura (`fresco`): "íntegra" é a conferência feita agora.
  const [lidos, setLidos] = useState<Map<string, EstadoRegistro>>();
  const [filtro, setFiltro] = useState<Filtro>("todas");
  const [laudoDe, setLaudoDe] = useState<string>();
  const [verificar, setVerificar] = useState<Dossie>();

  useEffect(() => {
    let ativo = true;
    Promise.all(
      consultas.map(async (c) => [c.queryId, await lerRegistro(c.queryId, { fresco: true })] as const),
    ).then((pares) => {
      if (ativo) setLidos(new Map(pares));
    });
    return () => {
      ativo = false;
    };
  }, [consultas]);

  const estados = consultas.map((c) => lidos?.get(c.queryId));
  const integras = estados.filter((e) => e?.tipo === "integro").length;
  const ruins = estados.filter(ruim).length;
  const semConferencia = estados.filter((e) => e?.tipo === "indisponivel").length;

  const resumo = [
    plural(consultas.length, "consulta", "consultas"),
    plural(integras, "íntegra", "íntegras"),
    `${ruins} ${ruins === 1 ? "não confere" : "não conferem"}`,
    ...(semConferencia > 0 ? [`${semConferencia} sem conferência`] : []),
  ].join(" · ");

  const visiveis = consultas.filter((c) => {
    const e = lidos?.get(c.queryId);
    return filtro === "todas" || (filtro === "integras" ? e?.tipo === "integro" : ruim(e));
  });

  return (
    <>
      <header className="flex flex-col gap-1.5 px-[30px] pb-5">
        <span className="rotulo truncate tracking-[0.16em] text-primary">Auditoria · {audit.meta.name}</span>
        <DialogTitle className="text-[32px] leading-[1.1] tracking-[-0.01em]">Registro de consultas</DialogTitle>
        <DialogDescription className="max-w-[600px] text-[14.5px] leading-[1.55]">
          O histórico do que foi perguntado nesta auditoria e do que o sistema leu para responder. Cada consulta tem um
          laudo para anexar ao papel de trabalho.
        </DialogDescription>
      </header>

      <div className="flex flex-wrap items-center gap-2 border-y px-[30px] py-[11px]">
        <span className="rotulo flex-1 tracking-[0.14em] text-muted-foreground">
          {lidos ? resumo : "Conferindo os registros…"}
        </span>
        <div role="group" aria-label="Filtrar por situação do registro" className="flex gap-1.5">
          {FILTROS.map(({ valor, rotulo }) => {
            const ligado = filtro === valor;
            return (
              <button
                key={valor}
                type="button"
                aria-pressed={ligado}
                onClick={() => setFiltro(valor)}
                className={cn(
                  "h-6 cursor-pointer rounded-md border px-2.5 outline-none transition-colors duration-150",
                  "focus-visible:ring-3 focus-visible:ring-ring/30",
                  ligado
                    ? "border-primary bg-[color-mix(in_oklab,var(--primary)_8%,var(--card))] text-primary"
                    : "border-input bg-card text-muted-foreground hover:text-foreground",
                )}
              >
                <span className="rotulo tracking-[0.12em]">{rotulo}</span>
              </button>
            );
          })}
        </div>
      </div>

      <ul aria-label="Consultas registradas" className="min-h-0 flex-1 overflow-y-auto">
        {!lidos && consultas.length > 0 ? (
          <li className="flex items-center justify-center gap-3 px-[30px] py-16">
            <Pontos />
            <span className="rotulo tracking-[0.1em] text-muted-foreground">Conferindo os registros…</span>
          </li>
        ) : visiveis.length === 0 ? (
          <li className="px-[30px] py-12 text-center text-[14.5px] text-muted-foreground">
            {consultas.length === 0
              ? "Nenhuma consulta desta auditoria foi registrada ainda."
              : "Nenhuma consulta nesta situação."}
          </li>
        ) : (
          visiveis.map((c) => (
            <LinhaConsulta
              key={c.queryId}
              consulta={c}
              // Consulta que terminou com a lista aberta ainda não foi conferida
              // (a releitura vem do efeito acima). Sem o "carregando", a linha
              // lia `undefined.tipo` e derrubava a tela inteira (achado em 10/11).
              estado={lidos?.get(c.queryId) ?? { tipo: "carregando" }}
              onLaudo={() => setLaudoDe(c.queryId)}
              onVerificar={(d) => setVerificar(d)}
            />
          ))
        )}
      </ul>

      <footer className="flex items-center gap-4 px-[30px] pt-4 pb-5">
        <p className="flex-1 text-[12.5px] leading-normal text-muted-foreground">
          Os registros ficam só neste computador. Consultas interrompidas antes do fim não são registradas.
        </p>
        <DialogClose render={<Button variant="outline" className="h-[34px] px-4 text-[15px] font-normal" />}>
          Fechar
        </DialogClose>
      </footer>

      {/* Diálogos aninhados: dentro do popup do registro, como o Base UI pede. */}
      {laudoDe && (
        <LaudoDialog queryId={laudoDe} open onOpenChange={(a) => !a && setLaudoDe(undefined)} />
      )}
      <VerificarAcervo dossie={verificar} onOpenChange={(a) => !a && setVerificar(undefined)} />
    </>
  );
};

const LinhaConsulta = ({
  consulta,
  estado,
  onLaudo,
  onVerificar,
}: {
  consulta: ConsultaDaAuditoria;
  estado: EstadoRegistro;
  onLaudo: () => void;
  onVerificar: (dossie: Dossie) => void;
}) => {
  const dossie = estado.tipo === "integro" || estado.tipo === "nao_confere" ? estado.dossie : undefined;
  const pergunta = dossie?.pergunta_original || consulta.pergunta;
  const meta = dossie
    ? [
        quandoCurto(dossie.timestamp_iso),
        detalheDaConsulta(dossie),
        tempoDaConsulta(dossie),
        `nº ${numeroConsulta(dossie.query_id)}`,
      ].join(" · ")
    : `nº ${numeroConsulta(consulta.queryId)}`;

  const podeVerificar = estado.tipo === "integro";
  const dicaVerificar = podeVerificar
    ? "Refazer a busca com os documentos de hoje e comparar com esta consulta"
    : estado.tipo === "nao_confere"
      ? "Indisponível: o registro não confere"
      : "Indisponível: o registro não pôde ser lido";

  return (
    <li className="grid grid-cols-[22px_minmax(0,1fr)_auto] items-start gap-3.5 border-b px-[30px] py-4 animate-surgir">
      <span className="grid place-items-center pt-[3px]">
        {estado.tipo === "integro" ? (
          <Tickmark className="size-4" />
        ) : ruim(estado) ? (
          <AlertTriangle role="img" aria-label="Registro não confere" className="size-4 text-destructive" />
        ) : (
          <span className="text-muted-foreground">
            <IconeSelo tom="quieto" />
          </span>
        )}
      </span>

      <div className="flex min-w-0 flex-col gap-1.5">
        <p className="truncate text-[15.5px] leading-[1.4]" title={pergunta}>
          {pergunta || "—"}
        </p>
        <p className="rotulo tracking-[0.08em] text-muted-foreground">{meta}</p>
        {estado.tipo === "nao_confere" && (
          <p className="text-[12.5px] leading-normal text-destructive">
            O registro desta consulta não confere com o código gravado: pode ter sido alterado. A verificação do acervo
            fica indisponível.
          </p>
        )}
        {estado.tipo === "nao_encontrado" && (
          <p className="text-[12.5px] leading-normal text-destructive">
            O registro desta consulta não está neste computador: pode ter sido apagado. Laudo e verificação do acervo
            ficam indisponíveis.
          </p>
        )}
        {estado.tipo === "indisponivel" && (
          <p className="text-[12.5px] leading-normal text-muted-foreground">
            Não foi possível conferir o registro agora. {estado.motivo}
          </p>
        )}
      </div>

      <div className="flex items-center gap-0.5">
        <span title={dossie ? "Gerar o laudo desta consulta" : "Indisponível: o registro não pôde ser lido"}>
          <Button
            type="button"
            variant="ghost"
            size="xs"
            disabled={!dossie}
            onClick={onLaudo}
            aria-label="Gerar o laudo desta consulta"
          >
            <FileText />
            <span className="rotulo tracking-[0.1em]">Laudo</span>
          </Button>
        </span>
        <span title={dicaVerificar}>
          <Button
            type="button"
            variant="ghost"
            size="xs"
            disabled={!podeVerificar}
            onClick={() => dossie && onVerificar(dossie)}
            aria-label="Verificar se o acervo mudou desde esta consulta"
          >
            <RotateCcw />
            <span className="rotulo tracking-[0.1em]">Verificar acervo</span>
          </Button>
        </span>
      </div>
    </li>
  );
};
