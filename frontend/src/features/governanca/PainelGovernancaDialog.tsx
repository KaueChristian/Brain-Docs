import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  Shield,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { cn } from "cn";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  apiService,
  type CertificadoEliminacao,
  type EventoGovernanca,
  type InfoBackend,
  type NivelAcesso,
  type PerfilAcesso,
  type RelatorioOrfaos,
  type VerificacaoCadeiaLogs,
} from "@/services/apiService";
import {
  DESCRICAO_PERFIL,
  PERFIS_ORDENADOS,
  ROTULO_PERFIL,
  usePerfilAcesso,
} from "@/context/perfilAcessoContext";
import { Pontos } from "@/features/home/TrilhaAuditoria";

type Aba = "rbac" | "esquecimento" | "logs";

const ABAS: { id: Aba; rotulo: string }[] = [
  { id: "rbac", rotulo: "Acesso & LGPD" },
  { id: "esquecimento", rotulo: "Direito ao esquecimento" },
  { id: "logs", rotulo: "Log de governança" },
];

const ROTULO_NIVEL: Record<NivelAcesso, string> = {
  publico: "público",
  interno: "interno",
  confidencial: "confidencial",
  restrito: "restrito",
};

const ROTULO_EVENTO: Record<string, string> = {
  INGEST_COMPLETED: "Documento importado",
  INGEST_CANCELLED: "Importação cancelada",
  INGEST_FAILED: "Falha na importação",
  DOCUMENT_DELETED: "Documento removido",
  RIGHT_TO_ERASURE: "Eliminação LGPD",
  RBAC_CLASSIFICATION_CHANGED: "Classificação alterada",
  RBAC_ACCESS_DENIED: "Acesso bloqueado por permissão",
  QUERY_EXECUTED: "Consulta executada",
  ORPHANS_RECONCILED: "Limpeza de resíduos",
  SETTINGS_UPDATED: "Configurações alteradas",
  SETTINGS_RESET: "Configurações restauradas",
};

const ROTULO_CAMPO_EVENTO: Record<string, string> = {
  filename: "Arquivo",
  filenames: "Arquivos",
  nivel_acesso: "Nível de sigilo",
  novo_nivel: "Novo nível",
  nivel_anterior: "Nível anterior",
  perfil: "Perfil",
  perfil_acesso: "Perfil",
  motivo: "Motivo",
  query_id: "Consulta",
  certificado_id: "Certificado",
  pages_processed: "Páginas",
  entidades_mascaradas: "Dados ocultados",
  campos: "Campos alterados",
  pais_orfaos_removidos: "Registros removidos",
};

const formatarDetalhesEvento = (payload: Record<string, unknown>): string => {
  const partes: string[] = [];
  for (const [chave, valor] of Object.entries(payload)) {
    if (valor === null || valor === undefined || valor === "") continue;
    const rotulo = ROTULO_CAMPO_EVENTO[chave] ?? chave.replace(/_/g, " ");
    if (Array.isArray(valor)) {
      if (valor.length === 0) continue;
      partes.push(`${rotulo}: ${valor.join(", ")}`);
    } else if (typeof valor === "object") {
      const resumo = Object.entries(valor as Record<string, unknown>)
        .filter(([, v]) => v !== 0 && v !== false && v !== null && v !== undefined)
        .map(([k, v]) => `${k.replace(/_/g, " ")}: ${v}`)
        .join(", ");
      if (resumo) partes.push(`${rotulo}: ${resumo}`);
    } else if (typeof valor === "boolean") {
      partes.push(`${rotulo}: ${valor ? "sim" : "não"}`);
    } else {
      partes.push(`${rotulo}: ${String(valor)}`);
    }
  }
  return partes.join(" · ");
};

const formatarDataHora = (iso: string) => {
  try {
    const d = new Date(iso);
    return d.toLocaleString("pt-BR", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return iso;
  }
};

/**
 * Painel de Governança LGPD & RBAC (Etapa 7 — GOV-4 e REC-7).
 *
 * Reúne:
 * 1. Seleção do perfil RBAC ativo + status da pseudo-anonimização LGPD;
 * 2. Rotina administrativa de Direito ao Esquecimento (LGPD Art. 18, VI)
 *    com certificado SHA-256 + reconciliação de órfãos (REC-7);
 * 3. Log estruturado encadeado com verificação ao vivo da cadeia SHA-256.
 */
export const PainelGovernancaDialog = ({
  onDocumentosRemovidos,
  trigger,
}: {
  onDocumentosRemovidos?: (nomes: string[]) => Promise<void>;
  trigger?: React.ReactElement;
}) => {
  const [aberto, setAberto] = useState(false);

  return (
    <Dialog open={aberto} onOpenChange={setAberto}>
      <DialogTrigger
        render={
          trigger ?? (
            <Button
              variant="ghost"
              size="icon-sm"
              title="Privacidade (LGPD) e controle de acesso"
              aria-label="Privacidade e controle de acesso"
            />
          )
        }
      >
        <Shield />
      </DialogTrigger>

      <DialogContent
        showCloseButton={false}
        className="top-12 flex max-h-[calc(100vh-6rem)] translate-y-0 flex-col gap-0 p-0 pt-[26px] sm:max-w-[780px]"
      >
        {aberto && <ConteudoGovernanca onDocumentosRemovidos={onDocumentosRemovidos} />}
      </DialogContent>
    </Dialog>
  );
};

const ConteudoGovernanca = ({
  onDocumentosRemovidos,
}: {
  onDocumentosRemovidos?: (nomes: string[]) => Promise<void>;
}) => {
  const { perfil, definirPerfil } = usePerfilAcesso();
  const [aba, setAba] = useState<Aba>("rbac");
  const [infoBackend, setInfoBackend] = useState<InfoBackend | null>(null);

  // Estado da aba Esquecimento
  const [indexados, setIndexados] = useState<string[]>([]);
  const [classificacoes, setClassificacoes] = useState<Record<string, NivelAcesso>>({});
  const [carregandoDocs, setCarregandoDocs] = useState(false);
  const [selecionados, setSelecionados] = useState<Set<string>>(new Set());
  const [motivo, setMotivo] = useState("");
  const [incluirDossies, setIncluirDossies] = useState(true);
  const [confirmando, setConfirmando] = useState(false);
  const [executando, setExecutando] = useState(false);
  const [certificado, setCertificado] = useState<CertificadoEliminacao>();
  const [relatorioOrfaos, setRelatorioOrfaos] = useState<RelatorioOrfaos>();
  const [erroAcao, setErroAcao] = useState<string>();

  // Estado da aba Logs
  const [logs, setLogs] = useState<EventoGovernanca[]>([]);
  const [cadeia, setCadeia] = useState<VerificacaoCadeiaLogs>();
  const [filtroEvento, setFiltroEvento] = useState<string>("");
  const [carregandoLogs, setCarregandoLogs] = useState(false);

  const carregarStatus = useCallback(async () => {
    setInfoBackend(await apiService.status());
  }, []);

  const carregarDocumentos = useCallback(async () => {
    setCarregandoDocs(true);
    setErroAcao(undefined);
    try {
      const dados = await apiService.listarDocumentosIndexados();
      setIndexados(dados.indexados);
      setClassificacoes(dados.classificacoes);
    } catch (e) {
      setErroAcao(
        e instanceof TypeError
          ? "O sistema ainda está inicializando ou indisponível. Aguarde alguns instantes e tente novamente."
          : (e as Error).message,
      );
    } finally {
      setCarregandoDocs(false);
    }
  }, []);

  const carregarLogs = useCallback(async (tipo?: string) => {
    setCarregandoLogs(true);
    setErroAcao(undefined);
    try {
      const dados = await apiService.listarLogsGovernanca(100, tipo || undefined);
      setLogs(dados.items);
      setCadeia(dados.cadeia);
    } catch (e) {
      setErroAcao(
        e instanceof TypeError
          ? "O sistema ainda está inicializando ou indisponível. Aguarde alguns instantes e tente novamente."
          : (e as Error).message,
      );
    } finally {
      setCarregandoLogs(false);
    }
  }, []);

  useEffect(() => {
    carregarStatus();
  }, [carregarStatus]);

  useEffect(() => {
    if (aba === "esquecimento") carregarDocumentos();
    if (aba === "logs") carregarLogs(filtroEvento);
  }, [aba, filtroEvento, carregarDocumentos, carregarLogs]);

  const alternarSelecao = (nome: string) => {
    setSelecionados((prev) => {
      const next = new Set(prev);
      if (next.has(nome)) next.delete(nome);
      else next.add(nome);
      return next;
    });
    setConfirmando(false);
  };

  const executarEliminacao = async () => {
    const alvos = [...selecionados];
    if (alvos.length === 0) return;
    setExecutando(true);
    setErroAcao(undefined);
    setCertificado(undefined);
    try {
      const cert = await apiService.executarDireitoEsquecimento({
        filenames: alvos,
        motivo: motivo.trim() || undefined,
        incluir_dossies: incluirDossies,
      });
      setCertificado(cert);
      setSelecionados(new Set());
      setConfirmando(false);
      setMotivo("");
      if (onDocumentosRemovidos) {
        await onDocumentosRemovidos(alvos);
      }
      await carregarDocumentos();
    } catch (e) {
      setErroAcao((e as Error).message);
    } finally {
      setExecutando(false);
    }
  };

  const rodarReconciliacao = async () => {
    setExecutando(true);
    setErroAcao(undefined);
    try {
      const rel = await apiService.reconciliarOrfaos();
      setRelatorioOrfaos(rel);
      await carregarDocumentos();
    } catch (e) {
      setErroAcao((e as Error).message);
    } finally {
      setExecutando(false);
    }
  };

  return (
    <>
      <header className="flex flex-col gap-1.5 px-[30px] pb-5">
        <span className="rotulo tracking-[0.16em] text-primary">Privacidade · LGPD &amp; Acesso</span>
        <DialogTitle className="text-[30px] leading-[1.1] tracking-[-0.01em]">
          Controle de acesso e privacidade
        </DialogTitle>
        <DialogDescription className="max-w-[640px] text-[14px] leading-[1.55]">
          Defina o perfil de acesso das consultas e do leitor, execute a eliminação LGPD com verificação completa e
          confira a integridade do histórico de governança.
        </DialogDescription>
      </header>

      <div className="flex flex-wrap items-center gap-1.5 border-y px-[30px] py-[10px]">
        {ABAS.map(({ id, rotulo }) => {
          const ativa = aba === id;
          return (
            <button
              key={id}
              type="button"
              aria-pressed={ativa}
              onClick={() => {
                setAba(id);
                setErroAcao(undefined);
              }}
              className={cn(
                "h-7 cursor-pointer rounded-md border px-3 outline-none transition-colors duration-150",
                "focus-visible:ring-3 focus-visible:ring-ring/30",
                ativa
                  ? "border-primary bg-[color-mix(in_oklab,var(--primary)_8%,var(--card))] text-primary"
                  : "border-input bg-card text-muted-foreground hover:text-foreground",
              )}
            >
              <span className="rotulo tracking-[0.12em]">{rotulo}</span>
            </button>
          );
        })}
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-[30px] py-5">
        {erroAcao && (
          <div
            role="alert"
            className="mb-4 flex items-start gap-2 rounded-sm border border-destructive/30 bg-destructive/10 px-3 py-2 text-[13px] text-destructive"
          >
            <AlertTriangle className="mt-0.5 size-4 shrink-0" />
            <span>{erroAcao}</span>
          </div>
        )}

        {aba === "rbac" && (
          <div className="flex flex-col gap-5">
            <section className="flex flex-col gap-2.5">
              <h3 className="rotulo tracking-[0.14em] text-muted-foreground">
                Perfil de acesso ativo
              </h3>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {PERFIS_ORDENADOS.map((p: PerfilAcesso) => {
                  const ativo = perfil === p;
                  return (
                    <button
                      key={p}
                      type="button"
                      aria-pressed={ativo}
                      onClick={() => definirPerfil(p)}
                      className={cn(
                        "flex cursor-pointer flex-col gap-1 rounded-sm border px-3.5 py-3 text-left transition-colors duration-150",
                        "focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/30",
                        ativo
                          ? "border-primary bg-[color-mix(in_oklab,var(--primary)_7%,var(--card))]"
                          : "border-border bg-card hover:border-primary/40",
                      )}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-heading text-[16px] font-medium text-foreground">
                          {ROTULO_PERFIL[p]}
                        </span>
                        {ativo && (
                          <Badge variant="outline" className="rotulo border-primary/40 text-primary">
                            ativo
                          </Badge>
                        )}
                      </div>
                      <p className="text-[12.5px] leading-snug text-muted-foreground">{DESCRICAO_PERFIL[p]}</p>
                    </button>
                  );
                })}
              </div>
              <p className="text-[12.5px] leading-relaxed text-muted-foreground">
                Documentos com nível de sigilo acima do perfil selecionado ficam ocultos das consultas, das análises e
                do leitor de PDF. Você também pode alterar a classificação de cada documento clicando no rótulo abaixo
                do nome dele na barra lateral.
              </p>
            </section>

            <section className="flex flex-col gap-2 rounded-sm border bg-card p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="rotulo tracking-[0.14em] text-muted-foreground">
                  Proteção automática de dados pessoais (LGPD)
                </span>
                <Badge
                  variant="outline"
                  className={cn(
                    "rotulo",
                    infoBackend?.lgpd_anonimizacao !== false
                      ? "border-primary/40 text-primary"
                      : "border-achado/40 text-achado",
                  )}
                >
                  {infoBackend === null
                    ? "indisponível"
                    : infoBackend.lgpd_anonimizacao !== false
                      ? "ativa"
                      : "desligada"}
                </Badge>
              </div>
              <p className="text-[13px] leading-relaxed text-muted-foreground">
                Ao importar documentos, o sistema oculta automaticamente CPFs, RGs, e-mails, telefones e nomes de
                pessoas físicas usando identificadores consistentes no arquivo (ex.:{" "}
                <code className="font-mono text-[11.5px]">[CPF_OCULTO_1]</code>), preservando empresas, órgãos públicos,
                normas e cláusulas.
              </p>
            </section>
          </div>
        )}

        {aba === "esquecimento" && (
          <div className="flex flex-col gap-4">
            <div className="flex items-center justify-between gap-2">
              <h3 className="rotulo tracking-[0.14em] text-muted-foreground">
                Documentos no acervo ({indexados.length})
              </h3>
              <div className="flex items-center gap-1.5">
                <Button
                  type="button"
                  size="xs"
                  variant="outline"
                  disabled={executando}
                  onClick={rodarReconciliacao}
                  title="Verifica e remove resíduos internos de documentos já excluídos"
                >
                  <RefreshCw className="size-3" />
                  Limpar resíduos
                </Button>
              </div>
            </div>

            {relatorioOrfaos && (
              <div className="rounded-sm border border-primary/30 bg-primary/[0.05] px-3 py-2 text-[12.5px] text-foreground">
                {relatorioOrfaos.pais_orfaos_removidos +
                  relatorioOrfaos.filhos_orfaos_removidos +
                  relatorioOrfaos.coordenadas_orfas_removidas ===
                0
                  ? "Acervo íntegro: nenhum resíduo encontrado."
                  : `Limpeza concluída: ${
                      relatorioOrfaos.pais_orfaos_removidos +
                      relatorioOrfaos.filhos_orfaos_removidos +
                      relatorioOrfaos.coordenadas_orfas_removidas
                    } registro(s) residual(is) removido(s) do índice.`}
              </div>
            )}

            {carregandoDocs ? (
              <div className="flex items-center justify-center gap-2 py-8">
                <Pontos />
                <span className="rotulo text-muted-foreground">Lendo acervo…</span>
              </div>
            ) : indexados.length === 0 ? (
              <p className="rounded-sm border border-dashed py-6 text-center text-[13.5px] text-muted-foreground">
                Nenhum documento indexado no acervo.
              </p>
            ) : (
              <ul className="flex max-h-[200px] flex-col gap-1.5 overflow-y-auto rounded-sm border bg-card p-2">
                {indexados.map((nome) => {
                  const marcado = selecionados.has(nome);
                  const nivel = classificacoes[nome] ?? "interno";
                  return (
                    <li key={nome}>
                      <label className="flex cursor-pointer items-center gap-2.5 rounded-sm px-2.5 py-1.5 hover:bg-background">
                        <input
                          type="checkbox"
                          checked={marcado}
                          onChange={() => alternarSelecao(nome)}
                          className="accent-primary"
                        />
                        <span className="min-w-0 flex-1 truncate font-mono text-[12px]">{nome}</span>
                        <Badge variant="outline" className="rotulo shrink-0 text-[9.5px]">
                          {ROTULO_NIVEL[nivel]}
                        </Badge>
                      </label>
                    </li>
                  );
                })}
              </ul>
            )}

            <div className="grid gap-3">
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="motivo-esquecimento" className="rotulo tracking-[0.12em] text-muted-foreground">
                  Motivo da eliminação (registrado no certificado)
                </Label>
                <Input
                  id="motivo-esquecimento"
                  value={motivo}
                  onChange={(e) => setMotivo(e.target.value)}
                  placeholder="Ex.: Solicitação do titular — LGPD Art. 18, VI"
                />
              </div>

              <label className="flex cursor-pointer items-center gap-2 text-[13px] text-foreground">
                <input
                  type="checkbox"
                  checked={incluirDossies}
                  onChange={(e) => setIncluirDossies(e.target.checked)}
                  className="accent-primary"
                />
                Eliminar também registros de consultas anteriores que contenham trechos dos documentos selecionados
              </label>

              {!confirmando ? (
                <div className="flex justify-end">
                  <Button
                    type="button"
                    variant="destructive"
                    size="sm"
                    disabled={selecionados.size === 0 || executando}
                    onClick={() => setConfirmando(true)}
                  >
                    <Trash2 className="size-3.5" />
                    Eliminar {selecionados.size > 0 ? `${selecionados.size} documento(s)` : "selecionados"}
                  </Button>
                </div>
              ) : (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-sm border border-destructive/40 bg-destructive/10 px-3 py-2.5">
                  <span className="text-[13px] text-destructive">
                    Ação irreversível: apaga o arquivo, seus dados de busca
                    {incluirDossies ? " e registros de consultas vinculados" : ""}. Confirmar?
                  </span>
                  <div className="flex gap-1.5">
                    <Button size="xs" variant="ghost" onClick={() => setConfirmando(false)} disabled={executando}>
                      Cancelar
                    </Button>
                    <Button size="xs" variant="destructive" onClick={executarEliminacao} disabled={executando}>
                      {executando ? "Eliminando…" : "Confirmar eliminação"}
                    </Button>
                  </div>
                </div>
              )}
            </div>

            {certificado && (
              <div className="flex flex-col gap-1.5 rounded-sm border border-primary/40 bg-card p-3.5 text-[12.5px]">
                <div className="flex items-center gap-2 text-primary">
                  <CheckCircle2 className="size-4 shrink-0" />
                  <span className="font-heading text-[15px] font-medium">
                    Certificado de Eliminação LGPD emitido
                  </span>
                </div>
                <p className="text-muted-foreground">
                  Remoção completa verificada:{" "}
                  <strong className="text-foreground">
                    {certificado.verificacao_zero_residuo ? "Sim (confirmado)" : "Falha na verificação"}
                  </strong>{" "}
                  · {certificado.eliminados.arquivos_originais} arquivo(s) e {certificado.eliminados.dossies}{" "}
                  registro(s) de consulta removidos definitivamente.
                </p>
                <p className="truncate font-mono text-[11px] text-muted-foreground" title={certificado.certificado_sha256}>
                  Código {certificado.certificado_id} · Verificação {certificado.certificado_sha256.slice(0, 24)}…
                </p>
              </div>
            )}
          </div>
        )}

        {aba === "logs" && (
          <div className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                {cadeia ? (
                  cadeia.integro ? (
                    <Badge variant="outline" className="rotulo gap-1.5 border-primary/40 text-primary">
                      <ShieldCheck className="size-3.5" />
                      Cadeia SHA-256 íntegra · {cadeia.total} evento(s)
                    </Badge>
                  ) : (
                    <Badge variant="outline" className="rotulo gap-1.5 border-destructive/40 text-destructive">
                      <AlertTriangle className="size-3.5" />
                      Integridade violada ({cadeia.erro})
                    </Badge>
                  )
                ) : (
                  <span className="rotulo text-muted-foreground">Conferindo cadeia…</span>
                )}
              </div>

              <div className="flex items-center gap-1.5">
                <select
                  aria-label="Filtrar eventos por tipo"
                  value={filtroEvento}
                  onChange={(e) => setFiltroEvento(e.target.value)}
                  className="h-7 rounded-md border border-input bg-card px-2 font-mono text-[11px] text-foreground outline-none focus-visible:ring-3 focus-visible:ring-ring/30"
                >
                  <option value="">Todos os eventos</option>
                  {Object.entries(ROTULO_EVENTO).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
                <Button size="icon-xs" variant="ghost" onClick={() => carregarLogs(filtroEvento)} title="Atualizar">
                  <RefreshCw className="size-3.5" />
                </Button>
              </div>
            </div>

            {carregandoLogs ? (
              <div className="flex items-center justify-center gap-2 py-8">
                <Pontos />
                <span className="rotulo text-muted-foreground">Carregando histórico de governança…</span>
              </div>
            ) : logs.length === 0 ? (
              <p className="rounded-sm border border-dashed py-8 text-center text-[13.5px] text-muted-foreground">
                Nenhum evento de governança registrado ainda.
              </p>
            ) : (
              <ul className="flex flex-col divide-y rounded-sm border bg-card">
                {logs.map((ev) => {
                  const detalhes = formatarDetalhesEvento(ev.payload);
                  return (
                    <li key={`${ev.seq}-${ev.entry_hash}`} className="flex flex-col gap-1 px-3.5 py-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-[10.5px] text-muted-foreground">#{ev.seq}</span>
                          <span className="text-[13.5px] font-medium text-foreground">
                            {ROTULO_EVENTO[ev.event_type] ?? ev.event_type}
                          </span>
                          {ev.level === "SECURITY" && (
                            <Badge variant="outline" className="rotulo border-achado/40 text-[9px] text-achado">
                              segurança
                            </Badge>
                          )}
                        </div>
                        <span className="font-mono text-[10.5px] text-muted-foreground">
                          {formatarDataHora(ev.timestamp_iso)}
                        </span>
                      </div>
                      {detalhes && (
                        <p className="break-words text-[12px] leading-snug text-muted-foreground">{detalhes}</p>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        )}
      </div>

      <footer className="flex items-center justify-between gap-4 border-t px-[30px] py-4">
        <p className="text-[12px] text-muted-foreground">
          Operação 100% local · nenhum dado pessoal ou registro de governança sai desta máquina.
        </p>
        <DialogClose render={<Button variant="outline" className="h-[34px] px-4 text-[14.5px] font-normal" />}>
          Fechar
        </DialogClose>
      </footer>
    </>
  );
};
