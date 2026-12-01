import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Cpu,
  Monitor,
  Moon,
  RefreshCw,
  RotateCcw,
  Settings,
  Sun,
} from "lucide-react";
import { cn } from "cn";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  apiService,
  type ConfiguracoesSistema,
  type ConfiguracoesSnapshot,
  type EstiloParecerId,
  type NivelAcesso,
} from "@/services/apiService";
import { useTema, type ModoTema } from "@/context/themeContext";
import { obterInfoArea, usePreferencias } from "@/context/preferenciasContext";
import { Pontos } from "@/features/home/TrilhaAuditoria";

type Aba = "operacao" | "ingestao" | "interface";

const ABAS: { id: Aba; rotulo: string }[] = [
  { id: "operacao", rotulo: "Funcionamento & IA" },
  { id: "ingestao", rotulo: "Ingestão & Privacidade" },
  { id: "interface", rotulo: "Interface & Fluxo" },
];

const NIVEIS_ORDENADOS: { id: NivelAcesso; rotulo: string; resumo: string }[] = [
  { id: "publico", rotulo: "Público", resumo: "Acessível a todos os perfis, incluindo Leitor." },
  { id: "interno", rotulo: "Interno", resumo: "Padrão corporativo (Auditor Júnior em diante)." },
  { id: "confidencial", rotulo: "Confidencial", resumo: "Restrito a Auditor Sênior e Administrador." },
  { id: "restrito", rotulo: "Restrito", resumo: "Acesso exclusivo ao perfil Administrador." },
];

const ESTILOS_ORDENADOS: EstiloParecerId[] = ["padrao", "executivo", "detalhado"];
const MODOS_RIGOR_ORDENADOS = ["rigoroso", "padrao", "abrangente"] as const;
const OPCOES_NUM_CTX = [8192, 16384, 32768];
const OPCOES_NUM_PREDICT = [1024, 2048, 3072, 4096];

/**
 * Diálogo de Configurações do Sistema (botão `Settings` na barra lateral).
 *
 * Controla de forma real e persistente:
 * 1. Funcionamento & IA (modelo LLM local no Ollama, rigor/limiar de relevância,
 *    estilo de redação, janela de contexto, teto de resposta e diretrizes extras);
 * 2. Ingestão & Privacidade (anonimização LGPD automática, nível RBAC padrão e
 *    pré-processamento OCR OpenCV — deskew/denoise/binarização);
 * 3. Interface & Fluxo (tema claro/escuro/sistema, abertura automática do leitor
 *    de PDF, data de referência padrão para vigência temporal e restauração).
 */
export const ConfiguracoesDialog = ({ trigger }: { trigger?: React.ReactElement }) => {
  const [aberto, setAberto] = useState(false);

  return (
    <Dialog open={aberto} onOpenChange={setAberto}>
      <DialogTrigger
        render={
          trigger ?? (
            <Button
              variant="ghost"
              size="icon-sm"
              title="Configurações do sistema"
              aria-label="Configurações"
            />
          )
        }
      >
        <Settings />
      </DialogTrigger>

      <DialogContent
        showCloseButton={false}
        className="top-10 flex max-h-[calc(100vh-5rem)] translate-y-0 flex-col gap-0 p-0 pt-[26px] sm:max-w-[780px]"
      >
        {aberto && <ConteudoConfiguracoes />}
      </DialogContent>
    </Dialog>
  );
};

const SwitchLinha = ({
  id,
  titulo,
  descricao,
  ativo,
  badge,
  onChange,
}: {
  id: string;
  titulo: string;
  descricao: string;
  ativo: boolean;
  badge?: string;
  onChange: (proximo: boolean) => void;
}) => (
  <div className="flex items-start justify-between gap-4 rounded-sm border bg-card px-4 py-3">
    <div className="flex min-w-0 flex-col gap-0.5">
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor={id} className="cursor-pointer text-[14px] font-medium text-foreground">
          {titulo}
        </label>
        {badge && (
          <Badge variant="outline" className="rotulo text-[9.5px] text-muted-foreground">
            {badge}
          </Badge>
        )}
      </div>
      <p className="text-[12.5px] leading-snug text-muted-foreground">{descricao}</p>
    </div>
    <button
      id={id}
      type="button"
      role="switch"
      aria-checked={ativo}
      onClick={() => onChange(!ativo)}
      className={cn(
        "relative mt-0.5 inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full border transition-colors duration-200",
        "focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/30",
        ativo ? "border-primary bg-primary" : "border-input bg-muted",
      )}
    >
      <span
        className={cn(
          "block size-4 rounded-full bg-card shadow-xs transition-transform duration-200",
          ativo ? "translate-x-5" : "translate-x-0.5",
        )}
      />
    </button>
  </div>
);

const ConteudoConfiguracoes = () => {
  const { modoTema, definirModoTema } = useTema();
  const { perfilAuditor, preferencias, atualizarPreferencias, restaurarPreferenciasLocais } = usePreferencias();

  const [aba, setAba] = useState<Aba>("operacao");
  const [snapshot, setSnapshot] = useState<ConfiguracoesSnapshot | null>(null);
  const [form, setForm] = useState<ConfiguracoesSistema | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [salvando, setSalvando] = useState(false);
  const [confirmandoReset, setConfirmandoReset] = useState(false);
  const [erro, setErro] = useState<string>();
  const [sucesso, setSucesso] = useState<string>();

  const carregar = useCallback(async () => {
    setCarregando(true);
    setErro(undefined);
    try {
      const dados = await apiService.obterConfiguracoes();
      setSnapshot(dados);
      setForm(dados.configuracoes);
    } catch {
      setErro("Não foi possível carregar as configurações. Aguarde o sistema iniciar completamente e tente novamente.");
    } finally {
      setCarregando(false);
    }
  }, []);

  useEffect(() => {
    carregar();
  }, [carregar]);

  const alteradoBackend = Boolean(
    snapshot &&
      form &&
      (form.llm_model !== snapshot.configuracoes.llm_model ||
        form.num_ctx !== snapshot.configuracoes.num_ctx ||
        form.num_predict !== snapshot.configuracoes.num_predict ||
        Math.abs(form.relevance_min_score - snapshot.configuracoes.relevance_min_score) > 0.0005 ||
        form.lgpd_anonymization_enabled !== snapshot.configuracoes.lgpd_anonymization_enabled ||
        form.rbac_default_level !== snapshot.configuracoes.rbac_default_level ||
        form.ocr_deskew !== snapshot.configuracoes.ocr_deskew ||
        form.ocr_denoise !== snapshot.configuracoes.ocr_denoise ||
        form.ocr_binarize !== snapshot.configuracoes.ocr_binarize ||
        form.estilo_parecer !== snapshot.configuracoes.estilo_parecer ||
        form.instrucoes_adicionais !== snapshot.configuracoes.instrucoes_adicionais),
  );

  const salvarBackend = async () => {
    if (!form) return;
    setSalvando(true);
    setErro(undefined);
    setSucesso(undefined);
    try {
      const atualizado = await apiService.atualizarConfiguracoes({
        llm_model: form.llm_model,
        num_ctx: form.num_ctx,
        num_predict: form.num_predict,
        relevance_min_score: form.relevance_min_score,
        lgpd_anonymization_enabled: form.lgpd_anonymization_enabled,
        rbac_default_level: form.rbac_default_level,
        ocr_deskew: form.ocr_deskew,
        ocr_denoise: form.ocr_denoise,
        ocr_binarize: form.ocr_binarize,
        estilo_parecer: form.estilo_parecer,
        instrucoes_adicionais: form.instrucoes_adicionais,
      });
      setSnapshot(atualizado);
      setForm(atualizado.configuracoes);
      setSucesso("Configurações salvas e aplicadas.");
    } catch (e) {
      setErro(
        e instanceof TypeError
          ? "Não foi possível salvar agora. Aguarde o sistema terminar de iniciar e tente novamente."
          : (e as Error).message,
      );
    } finally {
      setSalvando(false);
    }
  };

  const restaurarTudo = async () => {
    setSalvando(true);
    setErro(undefined);
    setSucesso(undefined);
    try {
      const restaurado = await apiService.restaurarConfiguracoes();
      setSnapshot(restaurado);
      setForm(restaurado.configuracoes);
      restaurarPreferenciasLocais();
      definirModoTema("sistema");
      setConfirmandoReset(false);
      setSucesso("Configurações padrão do Brain-Docs restauradas.");
    } catch (e) {
      setErro(
        e instanceof TypeError
          ? "Não foi possível restaurar agora. Aguarde o sistema terminar de iniciar e tente novamente."
          : (e as Error).message,
      );
    } finally {
      setSalvando(false);
    }
  };

  const alterarForm = (patch: Partial<ConfiguracoesSistema>) => {
    setForm((atual) => (atual ? { ...atual, ...patch } : atual));
    setSucesso(undefined);
  };

  const modelosChat = (snapshot?.modelos_ollama ?? []).filter((m) => !m.e_embedding);
  const modelosOpcoes = (() => {
    const lista = [...modelosChat];
    if (form?.llm_model && !lista.some((m) => m.name === form.llm_model)) {
      lista.unshift({ name: form.llm_model, size_mb: 0, e_embedding: false });
    }
    return lista;
  })();

  const areaAtualInfo = obterInfoArea(perfilAuditor.areaAtuacao);

  return (
    <>
      <header className="flex flex-col gap-1.5 px-[30px] pb-5">
        <span className="rotulo tracking-[0.16em] text-primary">Sistema · Parâmetros &amp; Operação</span>
        <DialogTitle className="text-[30px] leading-[1.1] tracking-[-0.01em]">
          Configurações do Brain-Docs
        </DialogTitle>
        <DialogDescription className="max-w-[640px] text-[14px] leading-[1.55]">
          Defina como o motor local analisa documentos, o rigor de abstenção, as regras de ingestão/privacidade e o
          comportamento da interface.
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
                setSucesso(undefined);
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
        <Button
          type="button"
          variant="ghost"
          size="icon-xs"
          onClick={carregar}
          title="Recarregar configurações"
          className="ml-auto"
        >
          <RefreshCw className="size-3.5" />
        </Button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-[30px] py-5">
        {erro && (
          <div
            role="alert"
            className="mb-4 flex items-start gap-2 rounded-sm border border-destructive/30 bg-destructive/10 px-3 py-2.5 text-[13px] text-destructive"
          >
            <AlertTriangle className="mt-0.5 size-4 shrink-0" />
            <span>{erro}</span>
          </div>
        )}

        {sucesso && (
          <div
            role="status"
            className="mb-4 flex items-start gap-2 rounded-sm border border-primary/35 bg-[color-mix(in_oklab,var(--primary)_7%,var(--card))] px-3 py-2.5 text-[13px] text-foreground"
          >
            <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-primary" />
            <span>{sucesso}</span>
          </div>
        )}

        {aba !== "interface" && carregando ? (
          <div className="flex items-center justify-center gap-2 py-12">
            <Pontos />
            <span className="rotulo text-muted-foreground">Carregando configurações…</span>
          </div>
        ) : (
          <>
            {/* ABA 1: FUNCIONAMENTO & IA */}
            {aba === "operacao" && form && snapshot && (
              <div className="flex flex-col gap-6">
                {/* Modelo LLM */}
                <section className="flex flex-col gap-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="rotulo tracking-[0.14em] text-muted-foreground">Modelo de inteligência artificial</h3>
                    <span className="font-mono text-[10.5px] text-muted-foreground">
                      {modelosChat.length > 0
                        ? `${modelosChat.length} modelo(s) disponível(is)`
                        : "Nenhum modelo disponível no momento"}
                    </span>
                  </div>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-[minmax(0,1fr)_auto]">
                    <select
                      aria-label="Modelo de inteligência artificial"
                      value={form.llm_model}
                      onChange={(e) => alterarForm({ llm_model: e.target.value })}
                      className="h-9 rounded-md border border-input bg-card px-3 font-mono text-[13px] text-foreground outline-none focus-visible:ring-3 focus-visible:ring-ring/30"
                    >
                      {modelosOpcoes.map((m) => (
                        <option key={m.name} value={m.name}>
                          {m.name}
                          {m.size_mb > 0 ? ` (${(m.size_mb / 1024).toFixed(1)} GB)` : " (ativo)"}
                        </option>
                      ))}
                    </select>
                    <div className="flex items-center rounded-md border bg-card/70 px-3 font-mono text-[11.5px] text-muted-foreground">
                      Indexação: {form.embedding_model}
                    </div>
                  </div>
                </section>

                {/* Rigor / Limiar de relevância */}
                <section className="flex flex-col gap-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="rotulo tracking-[0.14em] text-muted-foreground">
                      Rigor de relevância e abstenção
                    </h3>
                    <div className="flex items-center gap-2">
                      <Label htmlFor="cfg-limiar" className="font-mono text-[11px] text-muted-foreground">
                        limiar exato
                      </Label>
                      <Input
                        id="cfg-limiar"
                        type="number"
                        step="0.01"
                        min="0.50"
                        max="1.20"
                        value={form.relevance_min_score}
                        onChange={(e) => {
                          const v = parseFloat(e.target.value);
                          if (!Number.isNaN(v)) alterarForm({ relevance_min_score: v });
                        }}
                        className="h-7 w-20 font-mono text-[12px]"
                      />
                    </div>
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                    {MODOS_RIGOR_ORDENADOS.map((id) => {
                      const modo = snapshot.catalogos.modos_rigor[id];
                      if (!modo) return null;
                      const ativo = Math.abs(form.relevance_min_score - modo.limiar) < 0.005;
                      return (
                        <button
                          key={id}
                          type="button"
                          aria-pressed={ativo}
                          onClick={() => alterarForm({ relevance_min_score: modo.limiar })}
                          className={cn(
                            "flex cursor-pointer flex-col gap-1 rounded-sm border px-3 py-2.5 text-left transition-colors duration-150",
                            "focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/30",
                            ativo
                              ? "border-primary bg-[color-mix(in_oklab,var(--primary)_7%,var(--card))]"
                              : "border-border bg-card hover:border-primary/40",
                          )}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-heading text-[15.5px] font-medium text-foreground">
                              {modo.rotulo}
                            </span>
                            <span className="font-mono text-[11px] text-primary">{modo.limiar.toFixed(2)}</span>
                          </div>
                          <p className="text-[12px] leading-snug text-muted-foreground">{modo.resumo}</p>
                        </button>
                      );
                    })}
                  </div>
                </section>

                {/* Estilo de redação do parecer */}
                <section className="flex flex-col gap-2.5">
                  <h3 className="rotulo tracking-[0.14em] text-muted-foreground">Estilo de redação do parecer</h3>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                    {ESTILOS_ORDENADOS.map((id) => {
                      const info = snapshot.catalogos.estilos_parecer[id];
                      if (!info) return null;
                      const ativo = form.estilo_parecer === id;
                      return (
                        <button
                          key={id}
                          type="button"
                          aria-pressed={ativo}
                          onClick={() => alterarForm({ estilo_parecer: id })}
                          className={cn(
                            "flex cursor-pointer flex-col gap-1 rounded-sm border px-3 py-2.5 text-left transition-colors duration-150",
                            "focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/30",
                            ativo
                              ? "border-primary bg-[color-mix(in_oklab,var(--primary)_7%,var(--card))]"
                              : "border-border bg-card hover:border-primary/40",
                          )}
                        >
                          <span className="font-heading text-[15.5px] font-medium text-foreground">{info.rotulo}</span>
                          <p className="text-[12px] leading-snug text-muted-foreground">{info.resumo}</p>
                        </button>
                      );
                    })}
                  </div>
                </section>

                {/* Janela & teto de tokens */}
                <section className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="cfg-num-ctx" className="text-[13px]">
                      Janela de contexto
                    </Label>
                    <select
                      id="cfg-num-ctx"
                      value={form.num_ctx}
                      onChange={(e) => alterarForm({ num_ctx: Number(e.target.value) })}
                      className="h-9 rounded-md border border-input bg-card px-3 font-mono text-[13px] text-foreground outline-none focus-visible:ring-3 focus-visible:ring-ring/30"
                    >
                      {OPCOES_NUM_CTX.map((n) => (
                        <option key={n} value={n}>
                          {n.toLocaleString("pt-BR")} tokens{n === 16384 ? " (recomendado)" : ""}
                        </option>
                      ))}
                    </select>
                    <p className="text-[11.5px] text-muted-foreground">
                      Janelas maiores permitem analisar mais trechos de uma vez, mas exigem mais memória do computador.
                    </p>
                  </div>

                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="cfg-num-predict" className="text-[13px]">
                      Limite de tamanho da resposta
                    </Label>
                    <select
                      id="cfg-num-predict"
                      value={form.num_predict}
                      onChange={(e) => alterarForm({ num_predict: Number(e.target.value) })}
                      className="h-9 rounded-md border border-input bg-card px-3 font-mono text-[13px] text-foreground outline-none focus-visible:ring-3 focus-visible:ring-ring/30"
                    >
                      {OPCOES_NUM_PREDICT.map((n) => (
                        <option key={n} value={n}>
                          {n.toLocaleString("pt-BR")} tokens{n === 2048 ? " (recomendado)" : ""}
                        </option>
                      ))}
                    </select>
                    <p className="text-[11.5px] text-muted-foreground">
                      Define a extensão máxima do parecer sem interromper a conclusão.
                    </p>
                  </div>
                </section>

                {/* Diretrizes adicionais */}
                <section className="flex flex-col gap-1.5">
                  <div className="flex items-center justify-between">
                    <Label htmlFor="cfg-instrucoes" className="text-[13px]">
                      Diretrizes operacionais adicionais (opcional)
                    </Label>
                    <span className="font-mono text-[10.5px] text-muted-foreground">
                      {form.instrucoes_adicionais.length}/400
                    </span>
                  </div>
                  <Textarea
                    id="cfg-instrucoes"
                    rows={3}
                    maxLength={400}
                    value={form.instrucoes_adicionais}
                    onChange={(e) => alterarForm({ instrucoes_adicionais: e.target.value })}
                    placeholder="Ex.: Sempre destaque valores financeiros em reais e indique claramente o prazo-limite em dias úteis ou corridos."
                    className="min-h-[72px] text-[13.5px]"
                  />
                  <p className="text-[11.5px] text-muted-foreground">
                    Complementa a área de atuação ({areaAtualInfo.rotulo}) mantendo sempre a verificação automática das
                    citações e das evidências.
                  </p>
                </section>
              </div>
            )}

            {/* ABA 2: INGESTÃO & PRIVACIDADE */}
            {aba === "ingestao" && form && (
              <div className="flex flex-col gap-6">
                <section className="flex flex-col gap-2.5">
                  <h3 className="rotulo tracking-[0.14em] text-muted-foreground">Privacidade &amp; LGPD</h3>
                  <SwitchLinha
                    id="cfg-lgpd"
                    titulo="Proteção automática de dados pessoais (LGPD)"
                    descricao="Oculta automaticamente CPF, RG, e-mail, telefone e nomes de pessoas físicas ao importar documentos, substituindo cada dado por um identificador consistente em todo o arquivo."
                    ativo={form.lgpd_anonymization_enabled}
                    onChange={(v) => alterarForm({ lgpd_anonymization_enabled: v })}
                  />
                </section>

                <section className="flex flex-col gap-2.5">
                  <h3 className="rotulo tracking-[0.14em] text-muted-foreground">
                    Nível de sigilo padrão para novos documentos
                  </h3>
                  <p className="text-[12.5px] text-muted-foreground">
                    Aplicado quando o documento não traz marcação explícita de sigilo, não contém dados pessoais LGPD e
                    não é um ato normativo público.
                  </p>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {NIVEIS_ORDENADOS.map((nv) => {
                      const ativo = form.rbac_default_level === nv.id;
                      return (
                        <button
                          key={nv.id}
                          type="button"
                          aria-pressed={ativo}
                          onClick={() => alterarForm({ rbac_default_level: nv.id })}
                          className={cn(
                            "flex cursor-pointer flex-col gap-0.5 rounded-sm border px-3.5 py-2.5 text-left transition-colors duration-150",
                            "focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/30",
                            ativo
                              ? "border-primary bg-[color-mix(in_oklab,var(--primary)_7%,var(--card))]"
                              : "border-border bg-card hover:border-primary/40",
                          )}
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-heading text-[15.5px] font-medium text-foreground">{nv.rotulo}</span>
                            {ativo && (
                              <Badge variant="outline" className="rotulo border-primary/40 text-primary">
                                padrão
                              </Badge>
                            )}
                          </div>
                          <p className="text-[12px] text-muted-foreground">{nv.resumo}</p>
                        </button>
                      );
                    })}
                  </div>
                </section>

                <section className="flex flex-col gap-2.5">
                  <h3 className="rotulo tracking-[0.14em] text-muted-foreground">
                    Aprimoramento de leitura em documentos escaneados
                  </h3>
                  <div className="flex flex-col gap-2">
                    <SwitchLinha
                      id="cfg-ocr-deskew"
                      titulo="Alinhamento automático de páginas tortas"
                      descricao="Endireita páginas escaneadas inclinadas antes da leitura, melhorando significativamente o reconhecimento do texto."
                      ativo={form.ocr_deskew}
                      badge="recomendado"
                      onChange={(v) => alterarForm({ ocr_deskew: v })}
                    />
                    <SwitchLinha
                      id="cfg-ocr-denoise"
                      titulo="Limpeza de granulação e manchas"
                      descricao="Suaviza ruídos visuais em digitalizações de baixa qualidade. Pode deixar a importação um pouco mais lenta."
                      ativo={form.ocr_denoise}
                      onChange={(v) => alterarForm({ ocr_denoise: v })}
                    />
                    <SwitchLinha
                      id="cfg-ocr-binarize"
                      titulo="Alto contraste (preto e branco)"
                      descricao="Desligado por padrão: pode ajudar em páginas muito desbotadas, mas tende a reduzir a precisão em documentos já legíveis."
                      ativo={form.ocr_binarize}
                      onChange={(v) => alterarForm({ ocr_binarize: v })}
                    />
                  </div>
                </section>
              </div>
            )}

            {/* ABA 3: INTERFACE & FLUXO */}
            {aba === "interface" && (
              <div className="flex flex-col gap-6">
                {/* Aparência */}
                <section className="flex flex-col gap-2.5">
                  <h3 className="rotulo tracking-[0.14em] text-muted-foreground">Aparência da interface</h3>
                  <div className="grid grid-cols-3 gap-2">
                    {(
                      [
                        { id: "sistema", rotulo: "Seguir sistema", Icone: Monitor },
                        { id: "claro", rotulo: "Tema claro", Icone: Sun },
                        { id: "escuro", rotulo: "Tema escuro", Icone: Moon },
                      ] as { id: ModoTema; rotulo: string; Icone: typeof Sun }[]
                    ).map(({ id, rotulo, Icone }) => {
                      const ativo = modoTema === id;
                      return (
                        <button
                          key={id}
                          type="button"
                          aria-pressed={ativo}
                          onClick={() => definirModoTema(id)}
                          className={cn(
                            "flex cursor-pointer items-center justify-center gap-2 rounded-sm border px-3 py-2.5 text-[13.5px] transition-colors duration-150",
                            "focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/30",
                            ativo
                              ? "border-primary bg-[color-mix(in_oklab,var(--primary)_7%,var(--card))] font-medium text-primary"
                              : "border-border bg-card text-muted-foreground hover:text-foreground",
                          )}
                        >
                          <Icone className="size-4" />
                          <span>{rotulo}</span>
                        </button>
                      );
                    })}
                  </div>
                </section>

                {/* Comportamento do leitor e data de referência */}
                <section className="flex flex-col gap-3">
                  <h3 className="rotulo tracking-[0.14em] text-muted-foreground">Fluxo de auditoria</h3>
                  <SwitchLinha
                    id="cfg-leitor-auto"
                    titulo="Abrir leitor de PDF automaticamente ao concluir parecer"
                    descricao="Quando ligado, o painel do PDF abre sozinho no primeiro trecho conferido assim que o parecer termina. Desligue para abrir apenas ao clicar em uma citação."
                    ativo={preferencias.abrirLeitorAutomatico}
                    onChange={(v) => atualizarPreferencias({ abrirLeitorAutomatico: v })}
                  />

                  <div className="flex flex-col gap-2 rounded-sm border bg-card px-4 py-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <Calendar className="size-4 text-primary" />
                        <Label htmlFor="cfg-data-ref" className="text-[14px] font-medium text-foreground">
                          Data de referência padrão para vigência de normas
                        </Label>
                      </div>
                      {preferencias.dataReferenciaPadrao && (
                        <Button
                          type="button"
                          size="xs"
                          variant="ghost"
                          onClick={() => atualizarPreferencias({ dataReferenciaPadrao: "" })}
                        >
                          Usar hoje / data da pergunta
                        </Button>
                      )}
                    </div>
                    <p className="text-[12.5px] leading-snug text-muted-foreground">
                      Útil ao auditar exercícios anteriores (ex.: transações de 2019). Quando preenchida, todas as
                      consultas conferem a vigência das normas contra esta data.
                    </p>
                    <div className="flex items-center gap-3 pt-1">
                      <Input
                        id="cfg-data-ref"
                        type="date"
                        value={preferencias.dataReferenciaPadrao}
                        onChange={(e) => atualizarPreferencias({ dataReferenciaPadrao: e.target.value })}
                        className="h-8 w-44 font-mono text-[12.5px]"
                      />
                      <span className="font-mono text-[11px] text-muted-foreground">
                        {preferencias.dataReferenciaPadrao
                          ? `Ativa: ${preferencias.dataReferenciaPadrao}`
                          : "Sem data fixa (usa a data da pergunta ou hoje)"}
                      </span>
                    </div>
                  </div>
                </section>

                {/* Diagnóstico e restauração */}
                <section className="flex flex-col gap-2.5 border-t pt-4">
                  <div className="flex items-center gap-2">
                    <Cpu className="size-3.5 text-primary" />
                    <h3 className="rotulo tracking-[0.14em] text-muted-foreground">Ambiente local &amp; restauração</h3>
                  </div>
                  <div className="grid grid-cols-1 gap-2 rounded-sm border bg-card/70 px-4 py-3 font-mono text-[11.5px] text-muted-foreground sm:grid-cols-2">
                    <div>
                      Processamento: <span className="text-foreground">100% local</span>
                    </div>
                    <div>
                      Área ativa: <span className="text-foreground">{areaAtualInfo.rotulo}</span>
                    </div>
                    <div>
                      Modelo de IA: <span className="text-foreground">{form?.llm_model ?? "—"}</span>
                    </div>
                    <div>
                      Indexação: <span className="text-foreground">{form?.embedding_model ?? "—"}</span>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    {!confirmandoReset ? (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => setConfirmandoReset(true)}
                        disabled={salvando}
                        className="gap-1.5"
                      >
                        <RotateCcw className="size-3.5" />
                        Restaurar padrões calibrados
                      </Button>
                    ) : (
                      <div className="flex flex-wrap items-center gap-2 rounded-sm border border-achado/40 bg-achado/10 px-3 py-2 text-[12.5px]">
                        <span>Voltar IA, ingestão e interface aos padrões de fábrica?</span>
                        <Button
                          type="button"
                          size="xs"
                          variant="ghost"
                          onClick={() => setConfirmandoReset(false)}
                        >
                          Cancelar
                        </Button>
                        <Button
                          type="button"
                          size="xs"
                          variant="brand"
                          onClick={restaurarTudo}
                          disabled={salvando}
                        >
                          Confirmar restauração
                        </Button>
                      </div>
                    )}
                  </div>
                </section>
              </div>
            )}
          </>
        )}
      </div>

      <footer className="flex items-center justify-between gap-4 border-t px-[30px] py-4">
        <p className="text-[12px] text-muted-foreground">
          {aba === "interface"
            ? "Preferências de interface são aplicadas imediatamente."
            : "As alterações passam a valer na próxima consulta ou importação."}
        </p>
        <div className="flex items-center gap-2">
          <DialogClose render={<Button type="button" variant="outline" className="h-[34px] px-4 text-[14px] font-normal" />}>
            Fechar
          </DialogClose>
          {aba !== "interface" && (
            <Button
              type="button"
              variant="brand"
              disabled={salvando || carregando || !alteradoBackend}
              onClick={salvarBackend}
              className="h-[34px] px-4 text-[14px]"
            >
              {salvando ? "Salvando…" : "Salvar alterações"}
            </Button>
          )}
        </div>
      </footer>
    </>
  );
};
