import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowDown, PanelLeftOpen, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { AuditMessage, FonteConsultada } from "@/types/audit";
import { auditService } from "@/services/auditService";
import { dirService } from "@/services/dirService";
import { useCurrentAudit } from "@/context/CurrentAuditContext";
import { useAuditsResumed } from "@/context/AuditsResumedContext";
import { useSidebar } from "@/context/SidebarContext";
import { fileService } from "@/services/fileService";
import { API_BASE_URL, apiService } from "@/services/apiService";
import { useStatusBackend, type StatusBackend } from "@/hooks/useStatusBackend";
import { avancarTrilha, encerrarTrilha, type EtapaViva } from "./trilha";
import {
  MensagemAviso,
  MensagemErro,
  MensagemParecer,
  MensagemUsuario,
  RespostaEmConstrucao,
} from "./MensagensChat";
import { ConversaVazia } from "./ConversaVazia";
import { Composer } from "./Composer";

/** Distância do fim (px) abaixo da qual a conversa acompanha o texto novo. */
const TOLERANCIA_FIM = 64;

export const QueryTerminal = () => {
  const { currentAudit, setCurrentAudit } = useCurrentAudit();
  const { setAuditsResumed } = useAuditsResumed();
  const { aberta, alternar } = useSidebar();
  const navigate = useNavigate();
  const { status, info } = useStatusBackend();

  const [inputMessage, setInputMessage] = useState("");
  // Auditoria que está esperando um parecer. Guardar o id (e não só um
  // booleano) impede que a resposta em construção apareça dentro de outra
  // auditoria aberta no meio da espera.
  const [chatAuditId, setChatAuditId] = useState<string>();
  const [streamText, setStreamText] = useState("");
  const [trilha, setTrilha] = useState<EtapaViva[]>([]);
  const [noFim, setNoFim] = useState(true);

  const abortRef = useRef<AbortController>(undefined);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const rolagemRef = useRef<HTMLDivElement>(null);
  const conteudoRef = useRef<HTMLDivElement>(null);
  const noFimRef = useRef(true);

  const auditId = currentAudit?.meta.id;
  const mensagens = currentAudit?.contents ?? [];
  const isChatting = chatAuditId !== undefined;
  const conversandoAqui = isChatting && chatAuditId === auditId;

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

      // Mesmo histórico de antes, inclusive a pergunta atual (duplicação
      // registrada no §6 do PROJECT_CONTEXT, não alterada aqui). Só o `aviso`,
      // que é nota local da tela, fica de fora.
      const historyPayload: AuditMessage[] = [...audit.contents, userMsg]
        .filter((m) => m.role !== "aviso")
        .map((m) => ({
          role: m.role === "ai" ? "ai" : "user",
          content: m.content,
        }));

      const answer = await apiService.chatStream(trimmedMessage, historyPayload, {
        signal: controle.signal,
        onStage: (stage, info) => {
          trilhaAtual = avancarTrilha(trilhaAtual, stage, info, performance.now());
          setTrilha(trilhaAtual);
        },
        onToken: (t) => setStreamText((atual) => atual + t),
        onDone: (sources) => {
          fontes = sources.map((s) => ({ arquivo: s.filename, pagina: s.page ?? null }));
        },
      });

      const aiResponse: AuditMessage = {
        role: "ai",
        content: answer,
        trilha: encerrarTrilha(trilhaAtual, performance.now()),
        ...(fontes.length > 0 ? { fontes } : {}),
      };

      await auditService.logContent(id, aiResponse);
      anexar(id, aiResponse);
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

  return (
    <section className="flex flex-col h-full w-full min-w-0">
      <header className="h-14 shrink-0 flex items-center gap-2 border-b border-fio/80 px-4">
        {!aberta && (
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={alternar}
            title="Mostrar barra lateral (Ctrl+B)"
            aria-label="Mostrar barra lateral"
            className="animate-surgir"
          >
            <PanelLeftOpen />
          </Button>
        )}

        <h1
          key={auditId}
          className="min-w-0 truncate font-serif text-[1.3rem] leading-tight tracking-[-0.01em] animate-surgir"
        >
          {currentAudit?.meta.name}
        </h1>

        <div className="ml-auto flex shrink-0 items-center gap-2">
          <StatusMotor status={status} modelo={info?.llm} />
          <ExcluirAuditoria key={auditId} onExcluir={excluirAuditoria} />
        </div>
      </header>

      <div className="relative flex-1 min-h-0">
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
            className="mx-auto flex min-h-full w-full max-w-[48.5rem] flex-col gap-8 px-5 pt-8 pb-6"
          >
            {mensagens.length === 0 && !conversandoAqui ? (
              <ConversaVazia
                onEscolher={(pergunta) => {
                  setInputMessage(pergunta);
                  textareaRef.current?.focus();
                }}
              />
            ) : (
              mensagens.map((msg, idx) => {
                const key = `${auditId}-${idx}`;
                const ultima = idx === mensagens.length - 1 && !conversandoAqui;

                if (msg.role === "ai") return <MensagemParecer key={key} mensagem={msg} ultima={ultima} />;
                if (msg.role === "error") return <MensagemErro key={key} content={msg.content} />;
                if (msg.role === "aviso") return <MensagemAviso key={key} content={msg.content} />;
                return <MensagemUsuario key={key} content={msg.content} />;
              })
            )}

            {conversandoAqui && <RespostaEmConstrucao trilha={trilha} texto={streamText} />}
          </div>
        </div>

        {/* Esmaece o texto que passa por baixo do campo de pergunta. */}
        <div
          aria-hidden
          className="pointer-events-none absolute inset-x-0 bottom-0 h-6 bg-gradient-to-t from-papel to-transparent"
        />

        <button
          type="button"
          onClick={() => {
            noFimRef.current = true;
            rolarParaFim("smooth");
          }}
          aria-label="Ir para o fim da conversa"
          tabIndex={noFim ? -1 : 0}
          className={`
            absolute bottom-3 left-1/2 grid size-9 -translate-x-1/2 place-items-center rounded-full
            border border-fio bg-white text-tinta shadow-folha outline-none cursor-pointer
            transition-[opacity,transform] duration-200 ease-saida
            hover:bg-papel focus-visible:ring-3 focus-visible:ring-theme/30
            ${noFim ? "pointer-events-none translate-y-2 opacity-0" : "translate-y-0 opacity-100"}
          `}
        >
          <ArrowDown className="size-4" />
        </button>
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
        modelo={info?.llm}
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

const STATUS: Record<StatusBackend, { rotulo: string; ponto: string; caixa: string }> = {
  online: {
    rotulo: "Motor local ativo",
    ponto: "bg-theme",
    caixa: "border-fio bg-white/70 text-grafite",
  },
  offline: {
    rotulo: "Backend fora do ar",
    ponto: "bg-erro",
    caixa: "border-erro/25 bg-erro-soft text-erro",
  },
  verificando: {
    rotulo: "Verificando o backend",
    ponto: "bg-grafite/40",
    caixa: "border-fio bg-white/70 text-grafite",
  },
};

const StatusMotor = ({ status, modelo }: { status: StatusBackend; modelo?: string }) => {
  const { rotulo, ponto, caixa } = STATUS[status];

  return (
    <span
      role="status"
      title={`Backend em ${API_BASE_URL}${modelo ? ` · modelo ${modelo}` : ""}`}
      className={`hidden sm:inline-flex items-center gap-2 rounded-full border px-2.5 py-1 text-[12px] transition-colors duration-300 ${caixa}`}
    >
      <span className="relative flex size-2">
        {status === "online" && (
          <span aria-hidden className="absolute inset-0 rounded-full bg-theme animate-onda" />
        )}
        <span className={`relative size-2 rounded-full ${ponto}`} />
      </span>
      {rotulo}
    </span>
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
        className="hover:bg-erro-soft hover:text-erro"
      >
        <Trash2 />
      </Button>
    );
  }

  return (
    <div
      role="group"
      aria-label="Confirmar exclusão"
      className="flex items-center gap-1 rounded-full border border-erro/25 bg-erro-soft py-1 pl-3 pr-1 animate-surgir"
    >
      <span className="text-[12.5px] text-erro">Excluir a auditoria e a conversa?</span>
      <Button size="xs" variant="ghost" onClick={() => setConfirmando(false)} autoFocus>
        Cancelar
      </Button>
      <Button size="xs" variant="destructive" onClick={onExcluir}>
        Excluir
      </Button>
    </div>
  );
};
