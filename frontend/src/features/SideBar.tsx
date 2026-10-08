import { useAuditsResumed } from "@/context/AuditsResumedContext";
import { useOpenDoc } from "@/context/OpenFileContext";
import {
  AlertCircle,
  File,
  HelpCircle,
  PanelLeftClose,
  Plus,
  Settings,
  Table2,
  Upload,
  User,
  X,
} from "lucide-react";
import { Link } from "react-router-dom";
import { cn } from "cn";
import { NewAuditDialog } from "./home/NewAuditDialog";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Marca } from "@/components/Marca";
import { useLoadedDocs } from "@/context/LoadedDocsContext";
import { useCurrentAudit } from "@/context/CurrentAuditContext";
import { useSidebar } from "@/context/SidebarContext";
import { useUsuario } from "@/hooks/useUsuario";
import { fileService } from "@/services/fileService";
import type { AuditDoc, AuditMeta } from "@/types/audit";
import { dirService } from "@/services/dirService";
import {
  apiService,
  IngestCancelledError,
  IngestFailedError,
  INGEST_EXTENSIONS,
} from "@/services/apiService";
import { esquecerDocumentoNasAuditorias } from "@/services/documentService";
import { marcarFonteRemovida } from "./home/historico";
import { DocumentoImportado } from "./DocumentoImportado";
import { useRef, useState } from "react";

export const SideBar = () => {
  const { aberta, alternar } = useSidebar();
  const { currentAudit, setCurrentAudit } = useCurrentAudit();
  const { auditsResumed, setAuditsResumed } = useAuditsResumed();
  const { loadedDocs, setLoadedDocs } = useLoadedDocs();
  const usuario = useUsuario();

  const { setOpenDoc } = useOpenDoc();

  const [importando, setImportando] = useState<string>();
  const [cancelando, setCancelando] = useState(false);
  const [removendo, setRemovendo] = useState<string>();
  const [importError, setImportError] = useState<string>();
  // O pedido de cancelamento pode chegar ao backend antes de a indexação
  // começar; nesse caso a importação termina "com sucesso" e esta marca avisa
  // `importar` de que o arquivo precisa ser removido em seguida.
  const cancelouRef = useRef(false);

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
    setLoadedDocs((docs) => docs.filter((d) => d.name !== nome));
    setOpenDoc((aberto) => (aberto?.name === nome ? undefined : aberto));
  };

  const importar = async () => {
    if (!currentAudit) return;
    const auditId = currentAudit.meta.id;

    const result = await fileService.shallowOpen({
      filters: [{ name: "Documentos e planilhas", extensions: INGEST_EXTENSIONS }],
    });

    if (result.canceled || !result.filePath) return;

    const fileName = result.fileName || result.filePath;
    cancelouRef.current = false;
    setCancelando(false);
    setImportError(undefined);
    setImportando(fileName);
    try {
      const ingestao = await apiService.ingest(result.filePath, fileName);

      if (cancelouRef.current) {
        await apiService.removerDocumento(fileName);
        await aplicarRemocao(fileName);
        return;
      }

      const auditDoc: AuditDoc = {
        id: crypto.randomUUID(),
        name: result.fileName || "",
        ...(extensao(fileName) === "pdf" && ingestao.pages_processed
          ? { paginas: ingestao.pages_processed }
          : {}),
      };

      const metaPath = await dirService.auditMetaPath(auditId);
      const docsPath = await dirService.auditDocsPath(auditId);

      const docs: AuditDoc[] = JSON.parse(await fileService.read(docsPath));
      // Reimportar o mesmo nome substitui a entrada: o índice é por nome de
      // arquivo, então duas entradas apontariam para o mesmo documento e
      // remover uma deixaria a outra sem nada por trás.
      const jaListado = docs.findIndex((d) => d.name === auditDoc.name);
      if (jaListado >= 0) docs[jaListado] = { ...auditDoc, id: docs[jaListado].id };
      else docs.push(auditDoc);
      await fileService.write(docsPath, JSON.stringify(docs));

      const meta: AuditMeta = JSON.parse(await fileService.read(metaPath));
      meta.docs = docs.length;
      await fileService.write(metaPath, JSON.stringify(meta));

      // Atualiza a auditoria aberta e a contagem na lista; antes a lista
      // continuava mostrando "00 docs" até o app ser reaberto.
      setCurrentAudit((atual) =>
        atual?.meta.id === auditId
          ? { ...atual, docs, meta: { ...atual.meta, docs: docs.length } }
          : atual,
      );
      setAuditsResumed((lista) =>
        lista.map((a) => (a.id === auditId ? { ...a, docs: docs.length } : a)),
      );
    } catch (err: unknown) {
      if (err instanceof IngestCancelledError) {
        // O backend purgou o que havia entrado; uma entrada antiga de mesmo
        // nome (reimportação) ficaria apontando para um documento que não existe.
        await aplicarRemocao(fileName).catch(console.error);
      } else {
        console.error(err);
        if (err instanceof IngestFailedError) await aplicarRemocao(fileName).catch(console.error);
        setImportError(`${fileName}: ${(err as Error).message}`);
      }
    } finally {
      setImportando(undefined);
      setCancelando(false);
    }
  };

  const cancelarImportacao = async () => {
    if (!importando || cancelando) return;
    const nome = importando;
    cancelouRef.current = true;
    setCancelando(true);
    try {
      // Só responde depois que a indexação parou e o que ela gravou foi apagado.
      await apiService.removerDocumento(nome);
    } catch (err: unknown) {
      cancelouRef.current = false;
      setCancelando(false);
      setImportError(`Não foi possível cancelar ${nome}: ${mensagemDeFalha(err)}`);
    }
  };

  const removerDocumento = async (doc: AuditDoc) => {
    setImportError(undefined);
    setRemovendo(doc.name);
    try {
      await apiService.removerDocumento(doc.name);
      await aplicarRemocao(doc.name);
    } catch (err: unknown) {
      console.error(err);
      setImportError(`Não foi possível remover ${doc.name}: ${mensagemDeFalha(err)}`);
    } finally {
      setRemovendo(undefined);
    }
  };

  const recentes = [...auditsResumed].sort((a, b) => b.date.getTime() - a.date.getTime());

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

          <ul className="flex flex-col">
            {recentes.map((a, i) => {
              const ativa = currentAudit?.meta.id === a.id;
              return (
                <li
                  key={a.id}
                  className="animate-surgir"
                  style={{ animationDelay: `${Math.min(i, 8) * 40}ms` }}
                >
                  <Link
                    to={`/app/${a.id}`}
                    aria-current={ativa ? "page" : undefined}
                    className={cn(
                      "group/item relative flex flex-col gap-1 rounded-sm px-3.5 py-2 outline-none",
                      "transition-colors duration-200 ease-saida focus-visible:ring-3 focus-visible:ring-sidebar-ring/30",
                      ativa ? "bg-background" : "hover:bg-sidebar-accent",
                    )}
                  >
                    {/* A régua verde do item aberto é traçada de cima para baixo. */}
                    <span
                      aria-hidden
                      className={cn(
                        "absolute inset-y-0 left-0 w-0.5 origin-top bg-sidebar-primary",
                        "transition-transform duration-500 ease-saida",
                        ativa ? "scale-y-100" : "scale-y-0",
                      )}
                    />
                    <span
                      className={cn(
                        "truncate text-[14.8px] leading-[22px] transition-colors duration-200",
                        ativa ? "text-foreground" : "text-foreground/70 group-hover/item:text-foreground",
                      )}
                    >
                      {a.name}
                    </span>
                    <span className="rotulo tracking-[0.07em] text-muted-foreground">
                      {String(a.docs).padStart(2, "0")} docs · {dataCurta(a.date)}
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>

        {currentAudit && (
          <section
            aria-label="Documentos importados"
            className="flex max-h-[46%] min-h-0 shrink-0 flex-col border-t border-sidebar-border px-6 pt-5 pb-[18px]"
          >
            <div className="flex shrink-0 items-center justify-between">
              <h2 className="rotulo tracking-[0.19em] text-muted-foreground">
                Importados aqui
                <span className="ml-2 tracking-[0.12em]">
                  {String(currentAudit.docs.length).padStart(2, "0")}
                </span>
              </h2>
              <Button
                variant="ghost"
                size="xs"
                disabled={!!importando}
                onClick={importar}
                className="-mr-2 h-6 gap-2 font-heading text-[14.5px] font-semibold text-primary hover:bg-primary/[0.07] hover:text-primary [&_svg:not([class*=size-])]:size-[13px]"
              >
                <Upload />
                Importar
              </Button>
            </div>

            {importError && (
              <div
                role="alert"
                className="mt-3 flex shrink-0 items-start gap-2 rounded-sm border border-destructive/30 bg-destructive/10 px-2.5 py-2 text-xs text-destructive animate-surgir"
              >
                <AlertCircle className="mt-px size-3.5 shrink-0" />
                <p className="min-w-0 flex-1 break-words leading-snug">{importError}</p>
                <button
                  type="button"
                  onClick={() => setImportError(undefined)}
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
                    onAbrir={() => {
                      if (!loadedDocs?.includes(d)) {
                        setLoadedDocs(loadedDocs ? [...loadedDocs, d] : [d]);
                      }
                      setOpenDoc(d);
                      // TO-DO: abrir no visualizador (Etapa 4)
                    }}
                    onRemover={() => removerDocumento(d)}
                  />
                </li>
              ))}

              {importando && (
                <li className="animate-surgir" aria-live="polite">
                  <div className="flex flex-col gap-2 rounded-sm border border-dashed bg-background/60 px-3 py-2.5">
                    <div className="flex items-center gap-2.5">
                      <IconeArquivo nome={importando} />
                      <span className="min-w-0 flex-1 truncate text-[13.1px]">{importando}</span>
                    </div>
                    <div className="flex items-center gap-2.5">
                      <Progress
                        value={null}
                        aria-label={cancelando ? `Cancelando ${importando}` : `Indexando ${importando}`}
                        className="flex-1 flex-nowrap gap-0"
                        indicatorClassName="w-2/5 animate-indeterminado"
                      />
                      <span className="rotulo text-muted-foreground">
                        {cancelando ? "cancelando" : "indexando"}
                      </span>
                      <Button
                        variant="ghost"
                        size="xs"
                        disabled={cancelando}
                        onClick={cancelarImportacao}
                        title="Cancelar a importação e descartar o que já foi indexado"
                        className="-mr-1.5 h-5 px-1.5 text-[12px] hover:bg-destructive/10 hover:text-destructive"
                      >
                        <X />
                        Cancelar
                      </Button>
                    </div>
                  </div>
                </li>
              )}
            </ul>

            <p className="mt-2.5 shrink-0 font-mono text-[10px] leading-[1.45] text-muted-foreground">
              {currentAudit.docs.length === 0 && !importando
                ? "PDF e TXT entram na busca documental; CSV e JSON, no cálculo sobre dados. A busca consulta todo o acervo indexado, não só o que foi importado aqui."
                : "A ingestão pode levar de segundos a minutos conforme o tamanho e o tipo do arquivo."}
            </p>
          </section>
        )}

        <footer className="flex h-[61px] shrink-0 items-center gap-2.5 border-t border-sidebar-border px-6">
          <Button variant="ghost" size="icon-sm" title="Configurações" aria-label="Configurações">
            <Settings />
          </Button>
          <Button variant="ghost" size="icon-sm" title="Usuário" aria-label="Usuário">
            <User />
          </Button>
          <Button variant="ghost" size="icon-sm" title="Ajuda" aria-label="Ajuda">
            <HelpCircle />
          </Button>
          <span className="rotulo ml-auto truncate text-muted-foreground">{usuario}</span>
        </footer>
      </div>
    </aside>
  );
};

const TABULARES = ["csv", "json"];

/** Falha de rede vira instrução; as demais mantêm a mensagem do backend. */
const mensagemDeFalha = (err: unknown) =>
  err instanceof TypeError ? "o backend não respondeu. Confira se o servidor está rodando." : (err as Error).message;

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
