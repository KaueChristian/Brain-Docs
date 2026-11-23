import { useAuditsResumed } from "@/context/AuditsResumedContext";
import { useVisualizador } from "@/context/visualizadorContext";
import {
  AlertCircle,
  File,
  HelpCircle,
  Moon,
  PanelLeftClose,
  Plus,
  Sun,
  Table2,
  Upload,
  X,
} from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { cn } from "cn";
import { NewAuditDialog } from "./home/NewAuditDialog";
import { Button } from "@/components/ui/button";
import { Marca } from "@/components/Marca";
import { useCurrentAudit } from "@/context/CurrentAuditContext";
import { useSidebar } from "@/context/SidebarContext";
import { useUsuario } from "@/hooks/useUsuario";
import { obterInfoArea, usePreferencias } from "@/context/preferenciasContext";
import { useTema } from "@/context/themeContext";
import type { AuditDoc } from "@/types/audit";
import { apiService, type NivelAcesso, type PapelDoDocumento, type PapelNaAnalise } from "@/services/apiService";
import { esquecerDocumentoNasAuditorias } from "@/services/documentService";
import { marcarFonteRemovida } from "./home/historico";
import { ehPdf } from "./visualizador/marcacoes";
import { DocumentoImportado, type PapelDoItem } from "./DocumentoImportado";
import { ImportacaoEmCurso } from "./ImportacaoEmCurso";
import { PainelGovernancaDialog } from "./governanca/PainelGovernancaDialog";
import { ConfiguracoesDialog } from "./configuracoes/ConfiguracoesDialog";
import { PerfilDialog } from "./perfil/PerfilDialog";
import { mensagemDeFalha, useImportacao } from "./useImportacao";
import { useCallback, useEffect, useState } from "react";
import { auditService } from "@/services/auditService";
import type { AuditMeta } from "@/types/audit";
import { PastaAuditoria } from "./PastaAuditoria";

export const SideBar = () => {
  const { aberta, alternar } = useSidebar();
  const { currentAudit, setCurrentAudit } = useCurrentAudit();
  const { auditsResumed, setAuditsResumed } = useAuditsResumed();
  const usuario = useUsuario();
  const { perfilAuditor } = usePreferencias();
  const { tema, alternar: alternarTema } = useTema();
  const { estado: visualizador, abrirDocumento, esquecerDocumento } = useVisualizador();

  const [removendo, setRemovendo] = useState<string>();
  const navigate = useNavigate();
  const { abertas, alternarPasta, abrirPasta } = usePastasAbertas();

  // A auditoria na tela fica com a pasta aberta (criada agora, vinda da tela
  // inicial ou do atalho "continuar de onde parou").
  const idNaTela = currentAudit?.meta.id;
  useEffect(() => {
    if (idNaTela) abrirPasta(idNaTela);
  }, [idNaTela, abrirPasta]);

  const excluirAuditoria = async (id: string) => {
    try {
      await auditService.excluirAuditoria(id);
    } catch (err: unknown) {
      console.error(err);
      registrarErro(`Não foi possível excluir a auditoria: ${mensagemDeFalha(err)}`);
      return;
    }
    setAuditsResumed((lista) => lista.filter((a) => a.id !== id));
    if (currentAudit?.meta.id === id) {
      setCurrentAudit(undefined);
      navigate("/app");
    }
  };

  /**
   * Reflete na tela o desaparecimento de um documento do acervo: listas de
   * todas as auditorias (disco e estado), contagens, pareceres que o citaram e
   * o que estiver aberto no visualizador.
   */
  const aplicarRemocao = async (nome: string) => {
    const afetadas = await esquecerDocumentoNasAuditorias(nome);

    setCurrentAudit((atual) => {
      if (!atual) return atual;
      const dela = afetadas.find((a) => a.auditId === atual.meta.id);
      return {
        ...atual,
        docs: atual.docs.filter((d) => d.name !== nome),
        contents: marcarFonteRemovida(atual.contents, nome),
        meta: dela ? { ...atual.meta, docs: dela.docs } : atual.meta,
      };
    });
    setAuditsResumed((lista) =>
      lista.map((a) => {
        const dela = afetadas.find((f) => f.auditId === a.id);
        return dela ? { ...a, docs: dela.docs } : a;
      }),
    );
    esquecerDocumento(nome);
  };

  const { fila, erros, importar, cancelar, registrarErro, limparErros } = useImportacao({ aplicarRemocao });
  // A fila é global (sobrevive à troca de auditoria); cada auditoria mostra os seus.
  const filaAqui = fila.filter((i) => i.auditId === currentAudit?.meta.id);

  const removerDocumento = async (doc: AuditDoc) => {
    limparErros();
    setRemovendo(doc.name);
    try {
      await apiService.removerDocumento(doc.name);
      await aplicarRemocao(doc.name);
    } catch (err: unknown) {
      console.error(err);
      registrarErro(`Não foi possível remover ${doc.name}: ${mensagemDeFalha(err)}`);
    } finally {
      setRemovendo(undefined);
    }
  };

  // Diferenciais #4 e #5: o papel padrão de cada documento (referência ou
  // examinado), calculado pelo backend a partir do tipo e do título. Sem
  // backend, a lista fica sem o papel em vez de mostrar um palpite.
  const nomesDosDocs = (currentAudit?.docs ?? []).map((d) => d.name).join("\n");
  const [papeisPadrao, setPapeisPadrao] = useState<Record<string, PapelNaAnalise>>({});
  const [classificacoes, setClassificacoes] = useState<Record<string, NivelAcesso>>({});
  useEffect(() => {
    const nomes = nomesDosDocs ? nomesDosDocs.split("\n") : [];
    if (nomes.length === 0) return;
    let vivo = true;
    apiService
      .papeisDosDocumentos(nomes)
      .then((lista) => vivo && setPapeisPadrao(Object.fromEntries(lista.map((p) => [p.arquivo, p]))))
      .catch(() => vivo && setPapeisPadrao({}));
    apiService
      .classificacoesDosDocumentos(nomes)
      .then((mapa) => vivo && setClassificacoes(mapa))
      .catch(() => vivo && setClassificacoes({}));
    return () => {
      vivo = false;
    };
  }, [nomesDosDocs]);

  const NIVEIS_CICLO: NivelAcesso[] = ["publico", "interno", "confidencial", "restrito"];
  const trocarNivelAcesso = async (doc: AuditDoc) => {
    const atual = classificacoes[doc.name] ?? "interno";
    const proximo = NIVEIS_CICLO[(NIVEIS_CICLO.indexOf(atual) + 1) % NIVEIS_CICLO.length];
    try {
      await apiService.atualizarClassificacaoDocumento(doc.name, proximo);
      setClassificacoes((mapa) => ({ ...mapa, [doc.name]: proximo }));
    } catch (err: unknown) {
      console.error(err);
      registrarErro(`Não foi possível alterar a classificação de ${doc.name}: ${mensagemDeFalha(err)}`);
    }
  };

  const papelDoItem = (doc: AuditDoc): PapelDoItem | undefined => {
    const padrao = papeisPadrao[doc.name];
    if (!padrao) return undefined;
    return { papel: doc.papel ?? padrao.papel, escolhido: !!doc.papel && doc.papel !== padrao.papel, motivo: padrao.motivo };
  };

  const trocarPapel = async (doc: AuditDoc) => {
    const atual = papelDoItem(doc);
    const auditId = currentAudit?.meta.id;
    if (!atual || !auditId) return;
    const novo: PapelDoDocumento = atual.papel === "referencia" ? "examinado" : "referencia";
    // Voltar ao padrão apaga a escolha: o padrão do backend pode melhorar depois.
    const escolha = novo === papeisPadrao[doc.name]?.papel ? undefined : novo;
    try {
      const docs = await auditService.definirPapel(auditId, doc.name, escolha);
      setCurrentAudit((a) => (a && a.meta.id === auditId ? { ...a, docs } : a));
    } catch (err: unknown) {
      console.error(err);
      registrarErro(`Não foi possível trocar o papel de ${doc.name}: ${mensagemDeFalha(err)}`);
    }
  };

  const recentes = [...auditsResumed].sort((a, b) => ultimaAtividade(b) - ultimaAtividade(a));

  return (
    <aside
      aria-label="Auditorias"
      inert={!aberta}
      className={cn(
        "h-full shrink-0 overflow-hidden border-r bg-sidebar text-sidebar-foreground",
        "transition-[width,border-color] duration-300 ease-saida",
        aberta ? "w-[302px] border-sidebar-border" : "w-0 border-transparent",
      )}
    >
      {/* Largura fixa por dentro: o conteúdo não se reorganiza enquanto a
          barra abre e fecha, só é revelado. */}
      <div className="flex h-full w-[301px] flex-col">
        <header className="flex h-[110px] shrink-0 flex-col justify-center gap-3 border-b border-sidebar-border px-6 pt-2">
          <div className="flex items-center">
            <Link
              to="/app"
              className="flex min-w-0 items-center gap-3 rounded-md outline-none focus-visible:ring-3 focus-visible:ring-sidebar-ring/30"
            >
              <Marca className="size-8" />
              <span className="font-heading text-[32px] leading-none font-medium tracking-[-0.01em]">
                Brain-Docs
              </span>
            </Link>
            <Button
              variant="ghost"
              size="icon-sm"
              className="ml-auto -mr-1"
              onClick={alternar}
              title="Recolher barra lateral (Ctrl+B)"
              aria-label="Recolher barra lateral"
            >
              <PanelLeftClose />
            </Button>
          </div>
          <p className="rotulo tracking-[0.17em] text-muted-foreground">
            Sistema de auditoria RAG · local
          </p>
        </header>

        <div className="shrink-0 px-6 pt-5">
          <NewAuditDialog
            trigger={
              <Button variant="brand" size="xl" className="h-[46px] w-full text-[17.25px]">
                <Plus className="size-[18px]" strokeWidth={1.6} />
                Nova auditoria
              </Button>
            }
          />
        </div>

        <h2 className="rotulo mt-[22px] flex shrink-0 items-center justify-between px-6 tracking-[0.19em] text-muted-foreground">
          Auditorias recentes
          <span className="tracking-[0.12em]">{String(recentes.length).padStart(2, "0")}</span>
        </h2>

        <nav aria-label="Auditorias recentes" className="mt-3 min-h-0 flex-1 overflow-y-auto px-4 pb-3">
          {recentes.length === 0 && (
            <p className="px-3.5 py-3 text-[15px] leading-snug text-muted-foreground">
              Nenhuma auditoria ainda. Crie a primeira para começar a consultar o acervo.
            </p>
          )}

          <ul className="flex flex-col gap-0.5">
            {recentes.map((a, i) => (
              <li
                key={a.id}
                className="animate-surgir"
                style={{ animationDelay: `${Math.min(i, 8) * 40}ms` }}
              >
                <PastaAuditoria
                  audit={a}
                  aberta={abertas.has(a.id)}
                  ativa={currentAudit?.meta.id === a.id}
                  conversaAtiva={currentAudit?.meta.id === a.id ? currentAudit.conversaId : undefined}
                  quando={dataCurta(new Date(ultimaAtividade(a)))}
                  onAlternar={() => alternarPasta(a.id)}
                  onExcluir={() => excluirAuditoria(a.id)}
                />
              </li>
            ))}
          </ul>
        </nav>

        {currentAudit && (
          <section
            aria-label="Acervo da auditoria"
            className="flex max-h-[46%] min-h-0 shrink-0 flex-col border-t border-sidebar-border px-6 pt-5 pb-[18px]"
          >
            <div className="flex shrink-0 items-center justify-between">
              {/* REC-9: a consulta usa só estes documentos — o rótulo das capturas de
                  referência voltou a ser verdadeiro (era "Importados aqui", porque a
                  busca consultava o índice de todas as auditorias). */}
              <h2 className="rotulo tracking-[0.19em] text-muted-foreground">
                Acervo da auditoria
                <span className="ml-2 tracking-[0.12em]">
                  {String(currentAudit.docs.length).padStart(2, "0")}
                </span>
              </h2>
              <Button
                variant="ghost"
                size="xs"
                onClick={() => importar(currentAudit.meta.id)}
                className="-mr-2 h-6 gap-2 font-heading text-[14.5px] font-semibold text-primary hover:bg-primary/[0.07] hover:text-primary [&_svg:not([class*=size-])]:size-[13px]"
              >
                <Upload />
                Importar
              </Button>
            </div>

            {erros.length > 0 && (
              <div
                role="alert"
                className="mt-3 flex shrink-0 items-start gap-2 rounded-sm border border-destructive/30 bg-destructive/10 px-2.5 py-2 text-xs text-destructive animate-surgir"
              >
                <AlertCircle className="mt-px size-3.5 shrink-0" />
                <ul className="flex min-w-0 flex-1 flex-col gap-1">
                  {erros.map((erro, i) => (
                    <li key={i} className="break-words leading-snug">
                      {erro}
                    </li>
                  ))}
                </ul>
                <button
                  type="button"
                  onClick={limparErros}
                  aria-label="Fechar aviso"
                  className="shrink-0 cursor-pointer rounded-sm hover:bg-destructive/10"
                >
                  <X className="size-3.5" />
                </button>
              </div>
            )}

            <ul className="mt-1.5 flex min-h-0 flex-col gap-2 overflow-y-auto">
              {currentAudit.docs.map((d, i) => (
                <li key={d.id} className="animate-surgir" style={{ animationDelay: `${Math.min(i, 6) * 40}ms` }}>
                  <DocumentoImportado
                    doc={d}
                    icone={<IconeArquivo nome={d.name} />}
                    rotulo={d.paginas ? `${d.paginas} p` : extensao(d.name)}
                    removendo={removendo === d.name}
                    aberto={visualizador?.arquivo === d.name}
                    // O leitor só abre PDF: os demais tipos não têm página para mostrar.
                    onAbrir={ehPdf(d.name) ? () => abrirDocumento(d.name) : undefined}
                    onRemover={() => removerDocumento(d)}
                    papel={papelDoItem(d)}
                    onTrocarPapel={() => trocarPapel(d)}
                    nivelAcesso={classificacoes[d.name]}
                    onTrocarNivelAcesso={() => trocarNivelAcesso(d)}
                  />
                </li>
              ))}

              {filaAqui.map((item) => (
                <li key={item.id} className="animate-surgir">
                  <ImportacaoEmCurso
                    item={item}
                    icone={<IconeArquivo nome={item.nome} />}
                    onCancelar={() => cancelar(item)}
                  />
                </li>
              ))}
            </ul>

            <p className="mt-2.5 shrink-0 font-mono text-[10px] leading-[1.45] text-muted-foreground">
              {currentAudit.docs.length === 0 && filaAqui.length === 0
                ? "As perguntas desta auditoria consultam só os documentos importados aqui. PDF e TXT entram na busca documental; CSV e JSON, no cálculo sobre dados. Dá para escolher vários arquivos de uma vez."
                : "As perguntas desta auditoria consultam só estes documentos. Os arquivos são indexados um por vez, e a ingestão pode levar de segundos a minutos conforme o tamanho e o tipo."}
            </p>
          </section>
        )}

        <footer className="flex h-[61px] shrink-0 items-center gap-2.5 border-t border-sidebar-border px-6">
          <PainelGovernancaDialog
            onDocumentosRemovidos={async (nomes) => {
              for (const n of nomes) await aplicarRemocao(n);
            }}
          />
          <ConfiguracoesDialog />
          <PerfilDialog />
          <Button variant="ghost" size="icon-sm" title="Ajuda" aria-label="Ajuda">
            <HelpCircle />
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={alternarTema}
            title={tema === "escuro" ? "Mudar para o tema claro" : "Mudar para o tema escuro"}
            aria-label={tema === "escuro" ? "Mudar para o tema claro" : "Mudar para o tema escuro"}
          >
            {tema === "escuro" ? <Sun /> : <Moon />}
          </Button>
          <span
            className="rotulo ml-auto truncate text-muted-foreground"
            title={`${usuario}${perfilAuditor.cargo ? ` · ${perfilAuditor.cargo}` : ""} · ${obterInfoArea(perfilAuditor.areaAtuacao).rotulo}`}
          >
            {usuario}
          </span>
        </footer>
      </div>
    </aside>
  );
};

/** Criação da auditoria ou a última mensagem de qualquer conversa dela. */
const ultimaAtividade = (a: AuditMeta) =>
  Math.max(a.date.getTime(), ...a.conversas.map((c) => c.atualizada.getTime()));

const CHAVE_PASTAS = "brain-docs:pastas-abertas";

/**
 * Quais pastas estão abertas, lembrado entre aberturas do app. É conveniência
 * da tela: sem o armazenamento (bloqueado, apagado), todas começam fechadas.
 */
const usePastasAbertas = () => {
  const [abertas, setAbertas] = useState<Set<string>>(() => {
    try {
      const salvo = JSON.parse(localStorage.getItem(CHAVE_PASTAS) ?? "[]");
      return new Set(Array.isArray(salvo) ? salvo.filter((x) => typeof x === "string") : []);
    } catch {
      return new Set();
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem(CHAVE_PASTAS, JSON.stringify([...abertas]));
    } catch {
      /* sem armazenamento: só não lembra na próxima vez */
    }
  }, [abertas]);

  const alternarPasta = useCallback((id: string) => {
    setAbertas((atual) => {
      const nova = new Set(atual);
      if (nova.has(id)) nova.delete(id);
      else nova.add(id);
      return nova;
    });
  }, []);

  const abrirPasta = useCallback((id: string) => {
    setAbertas((atual) => (atual.has(id) ? atual : new Set(atual).add(id)));
  }, []);

  return { abertas, alternarPasta, abrirPasta };
};

const TABULARES = ["csv", "json"];

const extensao = (nome: string) => nome.split(".").pop()?.toLowerCase() ?? "";

/**
 * Ícone do arquivo. Distingue o que vai para a busca documental (PDF/TXT) do
 * que vai para o cálculo sobre dados (CSV/JSON): as duas rotas do backend
 * tratam esses arquivos de formas diferentes.
 */
const IconeArquivo = ({ nome }: { nome: string }) => {
  const Icone = TABULARES.includes(extensao(nome)) ? Table2 : File;
  return <Icone aria-hidden className="size-3.5 shrink-0 text-muted-foreground" strokeWidth={1.75} />;
};

const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];

const mesmoDia = (a: Date, b: Date) =>
  a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();

/** "hoje" para as de hoje; dia e mês (e ano, se outro) para as demais. */
const dataCurta = (date: Date) => {
  const agora = new Date();
  if (mesmoDia(date, agora)) return "hoje";
  const dia = `${String(date.getDate()).padStart(2, "0")} ${MESES[date.getMonth()]}`;
  return date.getFullYear() === agora.getFullYear() ? dia : `${dia} ${date.getFullYear()}`;
};
