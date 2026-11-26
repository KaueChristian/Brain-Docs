import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowDown, PanelLeftOpen, Trash2 } from "lucide-react";
import { cn } from "cn";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { AuditMessage, ConversaMeta, FonteConsultada } from "@/types/audit";
import { auditService } from "@/services/auditService";
import { useCurrentAudit } from "@/context/CurrentAuditContext";
import { useAuditsResumed } from "@/context/AuditsResumedContext";
import { useSidebar } from "@/context/SidebarContext";
import { useVisualizador } from "@/context/visualizadorContext";
import { ROTULO_PERFIL, usePerfilAcesso } from "@/context/perfilAcessoContext";
import { usePreferencias } from "@/context/preferenciasContext";
import { chaveDoParecer, marcacoesDoParecer, primeiraComDestaque } from "@/features/visualizador/marcacoes";
import { apiService, type ParecerEstruturado } from "@/services/apiService";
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
  const { perfil } = usePerfilAcesso();
  const { preferencias } = usePreferencias();

  const [inputMessage, setInputMessage] = useState("");
  // Conversa que está esperando um parecer (`chaveDaConversa`). Guardar qual
  // (e não só um booleano) impede que a resposta em construção apareça dentro
  // de outra conversa aberta no meio da espera.
  const [chatChave, setChatChave] = useState<string>();
  const [streamText, setStreamText] = useState("");
  const [trilha, setTrilha] = useState<EtapaViva[]>([]);
  const [noFim, setNoFim] = useState(true);
  // Parecer que acabou de ser emitido: ele assume o lugar da resposta que
  // estava sendo escrita sem repetir a animação de entrada (ver `CartaoParecer`).
  const [recemEmitida, setRecemEmitida] = useState<{ chave: string; idx: number }>();

  const abortRef = useRef<AbortController>(undefined);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const rolagemRef = useRef<HTMLDivElement>(null);
  const conteudoRef = useRef<HTMLDivElement>(null);
  const noFimRef = useRef(true);

  const auditId = currentAudit?.meta.id;
  const conversaId = currentAudit?.conversaId;
  const conversa = currentAudit?.meta.conversas.find((c) => c.id === conversaId);
  const chaveNaTela = auditId ? chaveDaConversa(auditId, conversaId) : undefined;
  const mensagens = currentAudit?.contents ?? [];
  const isChatting = chatChave !== undefined;
  const conversandoAqui = isChatting && chatChave === chaveNaTela;

  // A conversa que está na tela AGORA, para o fim de uma consulta (que pode
  // terminar depois de o usuário trocar de conversa) saber se ainda é a dela.
  const chaveNaTelaRef = useRef(chaveNaTela);
  useEffect(() => {
    chaveNaTelaRef.current = chaveNaTela;
  }, [chaveNaTela]);

  const anexar = (id: string, conv: string, msg: AuditMessage) =>
    setCurrentAudit((atual) =>
      atual?.meta.id === id && atual.conversaId === conv ? { ...atual, contents: [...atual.contents, msg] } : atual,
    );

  /** A lista de conversas da auditoria mudou no disco: reflete na barra e na tela. */
  const atualizarConversas = (id: string, conversas: ConversaMeta[]) => {
    setAuditsResumed((lista) => lista.map((a) => (a.id === id ? { ...a, conversas } : a)));
    setCurrentAudit((atual) => (atual?.meta.id === id ? { ...atual, meta: { ...atual.meta, conversas } } : atual));
  };

  const rolarParaFim = (comportamento: ScrollBehavior = "auto") => {
    const el = rolagemRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: comportamento });
  };

  // Ao abrir uma conversa: começa no fim, com o campo em foco.
  useLayoutEffect(() => {
    noFimRef.current = true;
    setNoFim(true);
    rolarParaFim();
    textareaRef.current?.focus();
  }, [chaveNaTela]);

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

    setChatChave(chaveDaConversa(id, audit.conversaId));
    setInputMessage("");
    setTrilha([]);
    setStreamText("");
    noFimRef.current = true;

    let trilhaAtual: EtapaViva[] = [];
    let fontes: FonteConsultada[] = [];

    // Numa conversa nova, a primeira pergunta cria a conversa (e lhe dá o
    // título). Ela usa o mesmo acervo da auditoria, mas começa sem histórico.
    let conv = audit.conversaId;

    try {
      if (!conv) {
        const { conversa: nova, conversas } = await auditService.criarConversa(id, trimmedMessage);
        conv = nova.id;
        const aindaNaTela = chaveNaTelaRef.current === chaveDaConversa(id, undefined);
        setChatChave(chaveDaConversa(id, conv));
        setCurrentAudit((atual) =>
          atual?.meta.id === id && !atual.conversaId
            ? { ...atual, conversaId: nova.id, contents: [], meta: { ...atual.meta, conversas } }
            : atual,
        );
        setAuditsResumed((lista) => lista.map((a) => (a.id === id ? { ...a, conversas } : a)));
        if (aindaNaTela) navigate(`/app/${id}/${nova.id}`, { replace: true });
      }

      const userMsg: AuditMessage = {
        role: "user",
        content: trimmedMessage,
      };

      anexar(id, conv, userMsg);
      atualizarConversas(id, await auditService.logContent(id, conv, userMsg));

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
      // Diferenciais #4 e #5: só o papel que o auditor escolheu; o resto é o padrão do backend.
      const papeis = Object.fromEntries(audit.docs.filter((d) => d.papel).map((d) => [d.name, d.papel!]));
      const answer = await apiService.chatStream(
        trimmedMessage,
        historyPayload,
        {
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
        },
        documentos,
        papeis,
        perfil,
        preferencias.dataReferenciaPadrao || undefined,
      );

      const aiResponse: AuditMessage = {
        role: "ai",
        content: answer,
        trilha: encerrarTrilha(trilhaAtual, performance.now()),
        ...(fontes.length > 0 ? { fontes } : {}),
        ...(ultimoQueryId ? { queryId: ultimoQueryId } : registroFalhou ? { registroFalhou: true } : {}),
        ...(parecer ? { parecer } : {}),
      };

      atualizarConversas(id, await auditService.logContent(id, conv, aiResponse));
      const idx = audit.contents.length + 1;
      const chave = chaveDaConversa(id, conv);
      setRecemEmitida({ chave, idx });
      anexar(id, conv, aiResponse);

      // Etapa 4 (rastreabilidade visual): o parecer chega e o leitor abre sozinho
      // no primeiro trecho conferido, na página certa e com o destaque — se a
      // preferência de abertura automática estiver ativa nas Configurações.
      if (preferencias.abrirLeitorAutomatico && parecer && chaveNaTelaRef.current === chave) {
        const marcacoes = marcacoesDoParecer(parecer, chaveDoParecer(chave, idx));
        const primeira = primeiraComDestaque(marcacoes);
        if (primeira) abrirMarcacao(marcacoes, primeira.id);
      }
    } catch (error: unknown) {
      // Notas da tela, nunca gravadas. Se a falha veio antes de a conversa
      // existir, ela aparece na conversa nova que continua aberta.
      const nota: AuditMessage = controle.signal.aborted
        ? { role: "aviso", content: "consulta interrompida — nenhum parecer foi emitido" }
        : { role: "error", content: mensagemDeErro(error) };
      if (conv) anexar(id, conv, nota);
      else
        setCurrentAudit((atual) =>
          atual?.meta.id === id && !atual.conversaId ? { ...atual, contents: [...atual.contents, nota] } : atual,
        );
    } finally {
      abortRef.current = undefined;
      setChatChave(undefined);
      setStreamText("");
      setTrilha([]);
    }
  };

  /** Apaga a conversa aberta. O acervo e as outras conversas da auditoria ficam. */
  const excluirConversa = async () => {
    if (!currentAudit?.conversaId) return;
    const id = currentAudit.meta.id;
    const conv = currentAudit.conversaId;

    if (chatChave === chaveDaConversa(id, conv)) abortRef.current?.abort();

    const conversas = await auditService.excluirConversa(id, conv);
    setAuditsResumed((lista) => lista.map((a) => (a.id === id ? { ...a, conversas } : a)));
    // Volta para uma conversa nova da mesma auditoria.
    setCurrentAudit((atual) =>
      atual?.meta.id === id
        ? { ...atual, conversaId: undefined, contents: [], meta: { ...atual.meta, conversas } }
        : atual,
    );
    navigate(`/app/${id}`);
  };

  const secao = currentAudit && {
    docs: String(currentAudit.docs.length).padStart(2, "0"),
    nome: currentAudit.meta.name,
    // Numa conversa nova, ainda sem pergunta, não há nota de início.
    iniciada: conversa ? dataDaSessao(conversa.criada) : undefined,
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
              {conversaId && <ExcluirConversa key={chaveNaTela} onExcluir={excluirConversa} />}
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
            {preferencias.dataReferenciaPadrao && (
              <Badge
                variant="outline"
                title={`Data de referência fixa para vigência de normas: ${preferencias.dataReferenciaPadrao}. Altere em Configurações → Interface & Fluxo.`}
                className="rotulo h-[26px] shrink-0 rounded-md border-primary/40 bg-[color-mix(in_oklab,var(--primary)_7%,var(--card))] px-2.5 text-[10px] font-medium tracking-[0.1em] text-primary"
              >
                Ref · {preferencias.dataReferenciaPadrao.split("-").reverse().join("/")}
              </Badge>
            )}
            {perfil !== "administrador" && (
              <Badge
                variant="outline"
                title={`Perfil de acesso ativo: ${ROTULO_PERFIL[perfil]}. Altere em Privacidade e acesso (escudo na barra lateral).`}
                className="rotulo h-[26px] shrink-0 rounded-md border-achado/40 bg-achado/10 px-2.5 text-[10px] font-medium tracking-[0.1em] text-achado"
              >
                Acesso · {ROTULO_PERFIL[perfil]}
              </Badge>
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
                {secao?.iniciada && <NotaDeSessao>Conversa iniciada · {secao.iniciada}</NotaDeSessao>}

                {mensagens.map((msg, idx) => {
                  const key = chaveDoParecer(chaveNaTela ?? "", idx);
                  const ultima = idx === mensagens.length - 1 && !conversandoAqui;
                  const semEntrada =
                    !!recemEmitida && recemEmitida.chave === chaveNaTela && recemEmitida.idx === idx;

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

/** Falha de rede vira instrução; as demais mantêm a mensagem de erro. */
const mensagemDeErro = (error: unknown) =>
  error instanceof TypeError
    ? "O sistema ainda está inicializando ou temporariamente indisponível. Aguarde alguns instantes e envie a pergunta novamente."
    : (error as Error).message;

const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];

/** "09 ago 2026 · 14:32": quando a conversa começou. */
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
  const dica =
    detalhe ??
    (status === "online"
      ? `Sistema pronto${modelo ? ` · modelo ${modelo}` : ""}`
      : status === "iniciando"
        ? "Inicializando o sistema local, aguarde alguns instantes…"
        : status === "verificando"
          ? "Verificando disponibilidade do sistema…"
          : "Sistema temporariamente indisponível");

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
 * Identifica uma conversa entre todas as auditorias. Sem `conversaId` é a
 * conversa nova (ainda não gravada) daquela auditoria.
 */
const chaveDaConversa = (auditId: string, conversaId: string | undefined) => `${auditId}/${conversaId ?? "nova"}`;

/**
 * Excluir apaga a conversa aberta do disco, com confirmação. A auditoria (o
 * acervo e as demais conversas) se exclui pela barra lateral.
 */
const ExcluirConversa = ({ onExcluir }: { onExcluir: () => void }) => {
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
        title="Excluir conversa"
        aria-label="Excluir conversa"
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
      <span className="text-[13px] text-destructive">Excluir esta conversa?</span>
      <Button size="xs" variant="ghost" onClick={() => setConfirmando(false)} autoFocus>
        Cancelar
      </Button>
      <Button size="xs" variant="destructive" onClick={onExcluir}>
        Excluir
      </Button>
    </div>
  );
};
