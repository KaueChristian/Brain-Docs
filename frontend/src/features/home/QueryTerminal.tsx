import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowDown, PanelLeftOpen, Trash2 } from "lucide-react";
import { cn } from "cn";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { AuditMessage, FonteConsultada } from "@/types/audit";
import { auditService } from "@/services/auditService";
import { dirService } from "@/services/dirService";
import { useCurrentAudit } from "@/context/CurrentAuditContext";
import { useAuditsResumed } from "@/context/AuditsResumedContext";
import { useSidebar } from "@/context/SidebarContext";
import { useVisualizador } from "@/context/visualizadorContext";
import { chaveDoParecer, marcacoesDoParecer, primeiraComDestaque } from "@/features/visualizador/marcacoes";
import { fileService } from "@/services/fileService";
import { API_BASE_URL, apiService, type ParecerEstruturado } from "@/services/apiService";
import { useStatusBackend, type StatusBackend } from "@/hooks/useStatusBackend";
import { useUsuario } from "@/hooks/useUsuario";
import { avancarTrilha, encerrarTrilha, type EtapaViva } from "./trilha";
import { historicoParaBackend } from "./historico";
import {
  MensagemAviso,
  MensagemErro,
  MensagemParecer,
  MensagemUsuario,
  NotaDeSessao,
  RespostaEmConstrucao,
} from "./MensagensChat";
import { ConversaVazia } from "./ConversaVazia";
import { RegistroConsultas } from "@/features/registro/RegistroConsultas";
import { Composer } from "./Composer";

/** Distância do fim (px) abaixo da qual a conversa acompanha o texto novo. */
const TOLERANCIA_FIM = 64;

export const QueryTerminal = () => {
  const { currentAudit, setCurrentAudit } = useCurrentAudit();
  const { setAuditsResumed } = useAuditsResumed();
  const { aberta, alternar } = useSidebar();
  const navigate = useNavigate();
  const { status, info, detalhe } = useStatusBackend();
  const usuario = useUsuario();
  const { abrirMarcacao } = useVisualizador();

  const [inputMessage, setInputMessage] = useState("");
  // Auditoria que está esperando um parecer. Guardar o id (e não só um
  // booleano) impede que a resposta em construção apareça dentro de outra
  // auditoria aberta no meio da espera.
  const [chatAuditId, setChatAuditId] = useState<string>();
  const [streamText, setStreamText] = useState("");
  const [trilha, setTrilha] = useState<EtapaViva[]>([]);
  const [noFim, setNoFim] = useState(true);
  // Parecer que acabou de ser emitido: ele assume o lugar da resposta que
  // estava sendo escrita sem repetir a animação de entrada (ver `CartaoParecer`).
  const [recemEmitida, setRecemEmitida] = useState<{ auditId: string; idx: number }>();

  const abortRef = useRef<AbortController>(undefined);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const rolagemRef = useRef<HTMLDivElement>(null);
  const conteudoRef = useRef<HTMLDivElement>(null);
  const noFimRef = useRef(true);

  const auditId = currentAudit?.meta.id;
  const mensagens = currentAudit?.contents ?? [];
  const isChatting = chatAuditId !== undefined;
  const conversandoAqui = isChatting && chatAuditId === auditId;

  // A auditoria que está na tela AGORA, para o fim de uma consulta (que pode
  // terminar depois de o usuário trocar de auditoria) saber se ainda é a dela.
  const auditIdNaTela = useRef(auditId);
  useEffect(() => {
    auditIdNaTela.current = auditId;
  }, [auditId]);

  const anexar = (id: string, msg: AuditMessage) =>
    setCurrentAudit((atual) =>
      atual?.meta.id === id ? { ...atual, contents: [...atual.contents, msg] } : atual,
    );

  const rolarParaFim = (comportamento: ScrollBehavior = "auto") => {
    const el = rolagemRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: comportamento });
  };

  // Ao abrir uma auditoria: começa no fim da conversa, com o campo em foco.
  useLayoutEffect(() => {
    noFimRef.current = true;
    setNoFim(true);
    rolarParaFim();
    textareaRef.current?.focus();
  }, [auditId]);

  // Qualquer crescimento do conteúdo (mensagem nova, texto do parecer sendo
  // revelado, trilha que ganha uma etapa) mantém o fim à vista — a menos que o
  // usuário tenha rolado para cima para reler algo.
  useEffect(() => {
    const conteudo = conteudoRef.current;
    if (!conteudo) return;
    const observador = new ResizeObserver(() => {
      if (noFimRef.current) rolarParaFim();
    });
    observador.observe(conteudo);
    return () => observador.disconnect();
  }, []);

  const aoRolar = () => {
    const el = rolagemRef.current;
    if (!el) return;
    const fim = el.scrollHeight - el.scrollTop - el.clientHeight < TOLERANCIA_FIM;
    noFimRef.current = fim;
    setNoFim(fim);
  };

  const handleSubmit = async () => {
    if (!currentAudit) return;

    const trimmedMessage = inputMessage.trim();
    if (!trimmedMessage || isChatting) return;

    const audit = currentAudit;
    const id = audit.meta.id;
    const controle = new AbortController();
    abortRef.current = controle;

    setChatAuditId(id);
    setInputMessage("");
    setTrilha([]);
    setStreamText("");
    noFimRef.current = true;

    let trilhaAtual: EtapaViva[] = [];
    let fontes: FonteConsultada[] = [];

    try {
      const userMsg: AuditMessage = {
        role: "user",
        content: trimmedMessage,
      };

      anexar(id, userMsg);
      await auditService.logContent(id, userMsg);

      // CTX-2 (Etapa 3): a conversa ANTERIOR, sem a pergunta atual — ela vai em
      // `question`; antes ia nos dois lugares (§6). O backend também limita o
      // tamanho e reduz pareceres antigos à conclusão (`api/janela.py`).
      // Pareceres que se apoiaram em documento depois removido ficam fora.
      const historyPayload = historicoParaBackend(audit.contents);

      let ultimoQueryId: string | undefined;
      let registroFalhou = false;
      let parecer: ParecerEstruturado | undefined;
      // REC-9: a consulta só usa os documentos desta auditoria (o "Acervo da
      // auditoria" da barra lateral). Antes, usava o índice de todas.
      const documentos = audit.docs.map((d) => d.name);
      const answer = await apiService.chatStream(trimmedMessage, historyPayload, {
        signal: controle.signal,
        onStage: (stage, info) => {
          trilhaAtual = avancarTrilha(trilhaAtual, stage, info, performance.now());
          setTrilha(trilhaAtual);
        },
        onToken: (t) => setStreamText((atual) => atual + t),
        onDone: (sources, queryId, final) => {
          fontes = sources.map((s) => ({ arquivo: s.filename, pagina: s.page ?? null }));
          // `done` sem `query_id`: o parecer saiu, mas o backend não gravou o
          // dossiê (ver `_registrar_dossie`). A tela precisa lembrar disso.
          if (queryId) ultimoQueryId = queryId;
          else registroFalhou = true;
          if (final?.parecer) parecer = final.parecer;
        },
      }, documentos);

      const aiResponse: AuditMessage = {
        role: "ai",
        content: answer,
        trilha: encerrarTrilha(trilhaAtual, performance.now()),
        ...(fontes.length > 0 ? { fontes } : {}),
        ...(ultimoQueryId ? { queryId: ultimoQueryId } : registroFalhou ? { registroFalhou: true } : {}),
        ...(parecer ? { parecer } : {}),
      };

      await auditService.logContent(id, aiResponse);
      const idx = audit.contents.length + 1;
      setRecemEmitida({ auditId: id, idx });
      anexar(id, aiResponse);

      // Etapa 4 (rastreabilidade visual): o parecer chega e o leitor abre sozinho
      // no primeiro trecho conferido, na página certa e com o destaque. Só o
      // parecer FINAL faz isso — o rascunho do streaming ainda não foi conferido,
      // e a página que o modelo declara lá pode mudar na conferência.
      if (parecer && auditIdNaTela.current === id) {
        const marcacoes = marcacoesDoParecer(parecer, chaveDoParecer(id, idx));
        const primeira = primeiraComDestaque(marcacoes);
        if (primeira) abrirMarcacao(marcacoes, primeira.id);
      }
    } catch (error: unknown) {
      if (controle.signal.aborted) {
        anexar(id, {
          role: "aviso",
          content: "consulta interrompida — nenhum parecer foi emitido",
        });
      } else {
        anexar(id, { role: "error", content: mensagemDeErro(error) });
      }
    } finally {
      abortRef.current = undefined;
      setChatAuditId(undefined);
      setStreamText("");
      setTrilha([]);
    }
  };

  const excluirAuditoria = async () => {
    if (!currentAudit) return;
    const id = currentAudit.meta.id;

    if (chatAuditId === id) abortRef.current?.abort();

    const generalDataPath = await dirService.generalDataPath();
    const general = JSON.parse(await fileService.read(generalDataPath));

    general.audits = general.audits.filter((a: string) => a != id);
    await fileService.write(generalDataPath, JSON.stringify(general));

    // Antes a auditoria excluída continuava na lista lateral, e a URL
    // continuava apontando para ela.
    setAuditsResumed((lista) => lista.filter((a) => a.id !== id));
    setCurrentAudit(undefined);
    navigate("/app");
    dirService.rmAuditDir(id);
  };

  const secao = currentAudit && {
    docs: String(currentAudit.docs.length).padStart(2, "0"),
    nome: currentAudit.meta.name,
    criada: dataDaSessao(currentAudit.meta.date),
  };

  return (
    // `@container/terminal`: com o leitor de documentos aberto a coluna estreita
    // sem a janela mudar, então o que se adapta à largura olha para a coluna
    // (`@max-[…]/terminal:`), não para a janela.
    <section className="@container/terminal flex h-full w-full min-w-0 flex-col">
      <header className="h-[110px] shrink-0 border-b bg-background">
        <div className="mx-auto flex h-full w-full max-w-[684px] flex-col justify-center gap-2 px-9">
          <div className="flex items-center gap-3">
            {!aberta && (
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={alternar}
                title="Mostrar barra lateral (Ctrl+B)"
                aria-label="Mostrar barra lateral"
                className="-ml-2 animate-surgir"
              >
                <PanelLeftOpen />
              </Button>
            )}
            <h1 className="min-w-0 truncate font-heading text-[29px] leading-none font-medium tracking-[-0.005em]">
              Terminal de consulta
            </h1>
            <div className="ml-auto flex shrink-0 items-center gap-0.5">
              <RegistroConsultas />
              <ExcluirAuditoria key={auditId} onExcluir={excluirAuditoria} />
            </div>
          </div>

          <div className="flex min-h-[26px] items-center gap-4">
            <p
              key={auditId}
              title={secao?.nome}
              className="rotulo min-w-0 flex-1 truncate tracking-[0.11em] text-muted-foreground animate-surgir"
            >
              {secao?.nome} · {secao?.docs} {currentAudit?.docs.length === 1 ? "documento" : "documentos"}
            </p>
            {info && (
              <p className="rotulo hidden max-w-[150px] shrink-0 text-left leading-[1.45] tracking-[0.1em] text-muted-foreground @min-[580px]/terminal:block">
                {info.llm} · {info.embeddings}
              </p>
            )}
            <StatusMotor status={status} modelo={info?.llm} detalhe={detalhe} />
          </div>
        </div>
      </header>

      <div className="relative min-h-0 flex-1">
        {/* Sem scroll anchoring: quem decide manter o fim à vista é o
            observador acima; o ajuste automático do navegador brigava com ele
            quando a resposta em construção era trocada pelo parecer final. */}
        <div
          ref={rolagemRef}
          onScroll={aoRolar}
          className="h-full overflow-y-auto [overflow-anchor:none]"
        >
          {/* Sem `key` aqui: o ResizeObserver guarda este elemento, e recriá-lo
              ao trocar de auditoria deixava o observador preso ao antigo. */}
          <div
            ref={conteudoRef}
            className="mx-auto flex min-h-full w-full max-w-[684px] flex-col gap-7 px-9 pt-[34px] pb-8"
          >
            {mensagens.length === 0 && !conversandoAqui ? (
              <ConversaVazia
                onEscolher={(pergunta) => {
                  setInputMessage(pergunta);
                  textareaRef.current?.focus();
                }}
              />
            ) : (
              <>
                <NotaDeSessao>Auditoria criada · {secao?.criada}</NotaDeSessao>

                {mensagens.map((msg, idx) => {
                  const key = chaveDoParecer(auditId ?? "", idx);
                  const ultima = idx === mensagens.length - 1 && !conversandoAqui;
                  const semEntrada =
                    !!recemEmitida && recemEmitida.auditId === auditId && recemEmitida.idx === idx;

                  if (msg.role === "ai")
                    return (
                      <MensagemParecer key={key} chave={key} mensagem={msg} ultima={ultima} semEntrada={semEntrada} />
                    );
                  if (msg.role === "error") return <MensagemErro key={key} content={msg.content} />;
                  if (msg.role === "aviso") return <MensagemAviso key={key} content={msg.content} />;
                  return <MensagemUsuario key={key} content={msg.content} usuario={usuario} />;
                })}
              </>
            )}

            {conversandoAqui && <RespostaEmConstrucao trilha={trilha} texto={streamText} />}
          </div>
        </div>

        {/* Esmaece o texto que passa por baixo do campo de pergunta. */}
        <div
          aria-hidden
          className="pointer-events-none absolute inset-x-0 bottom-0 h-6 bg-gradient-to-t from-background to-transparent"
        />

        <Button
          type="button"
          variant="outline"
          size="icon"
          onClick={() => {
            noFimRef.current = true;
            rolarParaFim("smooth");
          }}
          aria-label="Ir para o fim da conversa"
          tabIndex={noFim ? -1 : 0}
          className={cn(
            "absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full shadow-sm",
            "transition-[opacity,transform,background-color,border-color] duration-200 ease-saida",
            noFim ? "pointer-events-none translate-y-2 opacity-0" : "translate-y-0 opacity-100",
          )}
        >
          <ArrowDown />
        </Button>
      </div>

      <Composer
        value={inputMessage}
        onChange={setInputMessage}
        onSubmit={handleSubmit}
        onStop={() => {
          abortRef.current?.abort();
          textareaRef.current?.focus();
        }}
        isChatting={conversandoAqui}
        bloqueado={isChatting && !conversandoAqui}
        textareaRef={textareaRef}
      />
    </section>
  );
};

/** Falha de rede vira instrução; as demais mantêm a mensagem do backend. */
const mensagemDeErro = (error: unknown) =>
  error instanceof TypeError
    ? `O backend não respondeu em ${API_BASE_URL}. Confira se o servidor está rodando e envie a pergunta de novo.`
    : (error as Error).message;

const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];

/** "09 ago 2026 · 14:32": quando a auditoria foi criada. */
const dataDaSessao = (date: Date) => {
  const dia = String(date.getDate()).padStart(2, "0");
  const hora = date.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  return `${dia} ${MESES[date.getMonth()]} ${date.getFullYear()} · ${hora}`;
};

const STATUS: Record<StatusBackend, { rotulo: string; ponto: string; caixa: string }> = {
  online: {
    rotulo: "Online",
    ponto: "bg-primary",
    caixa: "border-primary/30 bg-primary/[0.04] text-primary",
  },
  offline: {
    rotulo: "Offline",
    ponto: "bg-destructive",
    caixa: "border-destructive/30 bg-destructive/10 text-destructive",
  },
  iniciando: {
    rotulo: "Iniciando",
    ponto: "bg-muted-foreground/50 animate-pulse",
    caixa: "border-border bg-card/70 text-muted-foreground",
  },
  verificando: {
    rotulo: "Verificando",
    ponto: "bg-muted-foreground/50",
    caixa: "border-border bg-card/70 text-muted-foreground",
  },
};

/** Estado real do backend local (`/api/status`), não um "online" fixo na tela. */
const StatusMotor = ({
  status,
  modelo,
  detalhe,
}: {
  status: StatusBackend;
  modelo?: string;
  detalhe?: string;
}) => {
  const { rotulo, ponto, caixa } = STATUS[status];
  const dica = detalhe ?? `Backend em ${API_BASE_URL}${modelo ? ` · modelo ${modelo}` : ""}`;

  return (
    <Badge
      variant="outline"
      role="status"
      title={dica}
      className={cn(
        "rotulo h-[26px] gap-2 rounded-md px-3 text-[10px] font-medium tracking-[0.12em]",
        "transition-colors duration-300",
        caixa,
      )}
    >
      <span className="relative flex size-1.5">
        {status === "online" && (
          <span aria-hidden className="absolute inset-0 rounded-full bg-primary animate-onda" />
        )}
        <span className={cn("relative size-1.5 rounded-full", ponto)} />
      </span>
      {rotulo}
    </Badge>
  );
};

/**
 * Excluir apaga a conversa inteira do disco. Antes era um clique só, sem
 * confirmação, num botão vermelho ao lado do título.
 */
const ExcluirAuditoria = ({ onExcluir }: { onExcluir: () => void }) => {
  const [confirmando, setConfirmando] = useState(false);

  useEffect(() => {
    if (!confirmando) return;
    const aoTeclar = (e: KeyboardEvent) => e.key === "Escape" && setConfirmando(false);
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
  }, [confirmando]);

  if (!confirmando) {
    return (
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => setConfirmando(true)}
        title="Excluir auditoria"
        aria-label="Excluir auditoria"
        className="hover:bg-destructive/10 hover:text-destructive"
      >
        <Trash2 />
      </Button>
    );
  }

  return (
    <div
      role="group"
      aria-label="Confirmar exclusão"
      className="flex items-center gap-1 rounded-md border border-destructive/30 bg-destructive/10 py-1 pr-1 pl-3 animate-surgir"
    >
      <span className="text-[13px] text-destructive">Excluir a auditoria e a conversa?</span>
      <Button size="xs" variant="ghost" onClick={() => setConfirmando(false)} autoFocus>
        Cancelar
      </Button>
      <Button size="xs" variant="destructive" onClick={onExcluir}>
        Excluir
      </Button>
    </div>
  );
};
