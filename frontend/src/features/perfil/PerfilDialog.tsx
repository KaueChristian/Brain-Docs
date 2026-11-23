import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Shield, User } from "lucide-react";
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
  AREAS_CATALOGO,
  formatarResponsavelLaudo,
  usePreferencias,
  type PerfilAuditor,
} from "@/context/preferenciasContext";
import {
  DESCRICAO_PERFIL,
  PERFIS_ORDENADOS,
  ROTULO_PERFIL,
  usePerfilAcesso,
} from "@/context/perfilAcessoContext";

/**
 * Diálogo de Perfil do Auditor e Área de Atuação (botão `User` na barra lateral).
 *
 * Persiste identificação profissional em `general.json` (assinatura do rodapé,
 * mensagens e cabeçalho do laudo em PDF) e sincroniza área de atuação + foco
 * profissional com o backend (`PATCH /api/settings`) para ajustar o prompt do
 * auditor e as perguntas iniciais da auditoria.
 */
export const PerfilDialog = ({ trigger }: { trigger?: React.ReactElement }) => {
  const [aberto, setAberto] = useState(false);

  return (
    <Dialog open={aberto} onOpenChange={setAberto}>
      <DialogTrigger
        render={
          trigger ?? (
            <Button
              variant="ghost"
              size="icon-sm"
              title="Perfil do auditor e área de atuação"
              aria-label="Perfil do auditor"
            />
          )
        }
      >
        <User />
      </DialogTrigger>

      <DialogContent
        showCloseButton={false}
        className="top-10 flex max-h-[calc(100vh-5rem)] translate-y-0 flex-col gap-0 p-0 pt-[26px] sm:max-w-[740px]"
      >
        {aberto && <ConteudoPerfil />}
      </DialogContent>
    </Dialog>
  );
};

const ConteudoPerfil = () => {
  const { perfilAuditor, salvarPerfilAuditor } = usePreferencias();
  const { perfil: perfilRbac, definirPerfil: definirPerfilRbac } = usePerfilAcesso();

  const [rascunho, setRascunho] = useState<PerfilAuditor>(perfilAuditor);
  const [salvando, setSalvando] = useState(false);
  const [feedback, setFeedback] = useState<{ tipo: "ok" | "aviso"; texto: string }>();

  useEffect(() => {
    setRascunho(perfilAuditor);
  }, [perfilAuditor]);

  const alterado =
    rascunho.nome !== perfilAuditor.nome ||
    rascunho.cargo !== perfilAuditor.cargo ||
    rascunho.registro !== perfilAuditor.registro ||
    rascunho.organizacao !== perfilAuditor.organizacao ||
    rascunho.areaAtuacao !== perfilAuditor.areaAtuacao ||
    rascunho.focoProfissional !== perfilAuditor.focoProfissional;

  const salvar = async (e?: React.FormEvent) => {
    e?.preventDefault();
    setSalvando(true);
    setFeedback(undefined);
    try {
      const res = await salvarPerfilAuditor(rascunho);
      if (res.backendSincronizado) {
        setFeedback({
          tipo: "ok",
          texto: "Perfil salvo. Identificação, sugestões de partida e especialização do motor atualizadas.",
        });
      } else {
        setFeedback({
          tipo: "aviso",
          texto: res.aviso ?? "Perfil salvo localmente; sincronize novamente quando o backend estiver online.",
        });
      }
    } finally {
      setSalvando(false);
    }
  };

  return (
    <form onSubmit={salvar} className="flex min-h-0 flex-1 flex-col">
      <header className="flex flex-col gap-1.5 border-b px-[30px] pb-5">
        <span className="rotulo tracking-[0.16em] text-primary">Perfil · Identificação &amp; Área de Atuação</span>
        <DialogTitle className="text-[30px] leading-[1.1] tracking-[-0.01em]">
          Perfil do auditor
        </DialogTitle>
        <DialogDescription className="max-w-[620px] text-[14px] leading-[1.55]">
          Define sua assinatura nos laudos em PDF e a especialização técnica do sistema (terminologia do parecer e
          perguntas sugeridas), mantendo intactas todas as regras de evidência.
        </DialogDescription>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-[30px] py-5">
        <div className="flex flex-col gap-6">
          {feedback && (
            <div
              role={feedback.tipo === "aviso" ? "alert" : "status"}
              className={cn(
                "flex items-start gap-2 rounded-sm border px-3 py-2.5 text-[13px]",
                feedback.tipo === "ok"
                  ? "border-primary/35 bg-[color-mix(in_oklab,var(--primary)_7%,var(--card))] text-foreground"
                  : "border-achado/40 bg-achado/10 text-foreground",
              )}
            >
              {feedback.tipo === "ok" ? (
                <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-primary" />
              ) : (
                <AlertTriangle className="mt-0.5 size-4 shrink-0 text-achado" />
              )}
              <span>{feedback.texto}</span>
            </div>
          )}

          {/* 1. Identificação profissional */}
          <section className="flex flex-col gap-3">
            <h3 className="rotulo tracking-[0.14em] text-muted-foreground">Identificação profissional</h3>
            <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="perfil-nome" className="text-[13px]">
                  Nome / assinatura
                </Label>
                <Input
                  id="perfil-nome"
                  value={rascunho.nome}
                  onChange={(e) => {
                    setRascunho((r) => ({ ...r, nome: e.target.value }));
                    setFeedback(undefined);
                  }}
                  placeholder="Ex.: Kauê Christian"
                  maxLength={80}
                />
              </div>

              <div className="flex flex-col gap-1.5">
                <Label htmlFor="perfil-cargo" className="text-[13px]">
                  Cargo ou função
                </Label>
                <Input
                  id="perfil-cargo"
                  value={rascunho.cargo}
                  onChange={(e) => {
                    setRascunho((r) => ({ ...r, cargo: e.target.value }));
                    setFeedback(undefined);
                  }}
                  placeholder="Ex.: Auditor Independente Sênior"
                  maxLength={80}
                />
              </div>

              <div className="flex flex-col gap-1.5">
                <Label htmlFor="perfil-registro" className="text-[13px]">
                  Registro profissional (opcional)
                </Label>
                <Input
                  id="perfil-registro"
                  value={rascunho.registro}
                  onChange={(e) => {
                    setRascunho((r) => ({ ...r, registro: e.target.value }));
                    setFeedback(undefined);
                  }}
                  placeholder="Ex.: CRC-GO 012345/O, OAB, CIA"
                  maxLength={60}
                />
              </div>

              <div className="flex flex-col gap-1.5">
                <Label htmlFor="perfil-org" className="text-[13px]">
                  Organização / órgão (opcional)
                </Label>
                <Input
                  id="perfil-org"
                  value={rascunho.organizacao}
                  onChange={(e) => {
                    setRascunho((r) => ({ ...r, organizacao: e.target.value }));
                    setFeedback(undefined);
                  }}
                  placeholder="Ex.: Controladoria Interna Municipal"
                  maxLength={100}
                />
              </div>
            </div>

            <div className="rounded-sm border bg-card/70 px-3.5 py-2.5 text-[12.5px] text-muted-foreground">
              <span className="rotulo mr-2 tracking-[0.12em]">Assinatura no laudo PDF:</span>
              <span className="font-medium text-foreground">{formatarResponsavelLaudo(rascunho)}</span>
            </div>
          </section>

          {/* 2. Área de atuação */}
          <section className="flex flex-col gap-3">
            <div className="flex items-baseline justify-between gap-2">
              <h3 className="rotulo tracking-[0.14em] text-muted-foreground">Área de atuação</h3>
              <span className="font-mono text-[10.5px] text-muted-foreground">
                afeta o prompt, as sugestões e o laudo
              </span>
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {AREAS_CATALOGO.map((area) => {
                const selecionada = rascunho.areaAtuacao === area.id;
                return (
                  <button
                    key={area.id}
                    type="button"
                    aria-pressed={selecionada}
                    onClick={() => {
                      setRascunho((r) => ({ ...r, areaAtuacao: area.id }));
                      setFeedback(undefined);
                    }}
                    className={cn(
                      "flex cursor-pointer flex-col gap-1 rounded-sm border px-3.5 py-3 text-left transition-colors duration-150",
                      "focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/30",
                      selecionada
                        ? "border-primary bg-[color-mix(in_oklab,var(--primary)_7%,var(--card))]"
                        : "border-border bg-card hover:border-primary/40",
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-heading text-[16px] leading-snug font-medium text-foreground">
                        {area.rotulo}
                      </span>
                      {selecionada && (
                        <Badge variant="outline" className="rotulo shrink-0 border-primary/40 text-primary">
                          ativa
                        </Badge>
                      )}
                    </div>
                    <p className="text-[12.5px] leading-snug text-muted-foreground">{area.resumo}</p>
                  </button>
                );
              })}
            </div>

            <div className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="perfil-foco" className="text-[13px]">
                  Foco ou especialidade complementar (opcional)
                </Label>
                <span className="font-mono text-[10.5px] text-muted-foreground">
                  {rascunho.focoProfissional.length}/200
                </span>
              </div>
              <Textarea
                id="perfil-foco"
                rows={2}
                maxLength={200}
                value={rascunho.focoProfissional}
                onChange={(e) => {
                  setRascunho((r) => ({ ...r, focoProfissional: e.target.value }));
                  setFeedback(undefined);
                }}
                placeholder="Ex.: Convênios federais, prestação de contas do SUS ou auditoria de contratos de TI."
                className="min-h-[60px] text-[13.5px]"
              />
            </div>
          </section>

          {/* 3. Perfil de acesso RBAC (atalho integrado) */}
          <section className="flex flex-col gap-2.5 border-t pt-4">
            <div className="flex items-center gap-2">
              <Shield className="size-3.5 text-primary" />
              <h3 className="rotulo tracking-[0.14em] text-muted-foreground">
                Perfil de acesso RBAC ativo nesta estação
              </h3>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {PERFIS_ORDENADOS.map((p) => {
                const ativo = perfilRbac === p;
                return (
                  <button
                    key={p}
                    type="button"
                    aria-pressed={ativo}
                    onClick={() => definirPerfilRbac(p)}
                    title={DESCRICAO_PERFIL[p]}
                    className={cn(
                      "cursor-pointer rounded-md border px-3 py-1.5 text-[12.5px] transition-colors duration-150",
                      "focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/30",
                      ativo
                        ? "border-primary bg-[color-mix(in_oklab,var(--primary)_9%,var(--card))] font-medium text-primary"
                        : "border-input bg-card text-muted-foreground hover:text-foreground",
                    )}
                  >
                    {ROTULO_PERFIL[p]}
                  </button>
                );
              })}
            </div>
            <p className="text-[12px] text-muted-foreground">{DESCRICAO_PERFIL[perfilRbac]}</p>
          </section>
        </div>
      </div>

      <footer className="flex items-center justify-between gap-4 border-t px-[30px] py-4">
        <p className="text-[12px] text-muted-foreground">
          Salvo localmente em <span className="font-mono">general.json</span> e sincronizado com o motor local.
        </p>
        <div className="flex items-center gap-2">
          <DialogClose render={<Button type="button" variant="outline" className="h-[34px] px-4 text-[14px] font-normal" />}>
            Fechar
          </DialogClose>
          <Button
            type="submit"
            variant="brand"
            disabled={salvando || !alterado}
            className="h-[34px] px-4 text-[14px]"
          >
            {salvando ? "Salvando…" : "Salvar perfil"}
          </Button>
        </div>
      </footer>
    </form>
  );
};
