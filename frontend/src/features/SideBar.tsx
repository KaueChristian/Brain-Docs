import { useAuditsResumed } from "@/context/AuditsResumedContext";
import { useOpenDoc } from "@/context/OpenFileContext";
import {
  AlertCircle,
  FileText,
  HelpCircle,
  PanelLeftClose,
  Settings,
  SquarePen,
  Table2,
  Upload,
  X,
} from "lucide-react";
import { Link } from "react-router-dom";
import { NewAuditDialog } from "./home/NewAuditDialog";
import { Button } from "@/components/ui/button";
import { Marca } from "@/components/ui/marca";
import { useLoadedDocs } from "@/context/LoadedDocsContext";
import { useCurrentAudit } from "@/context/CurrentAuditContext";
import { useSidebar } from "@/context/SidebarContext";
import { fileService } from "@/services/fileService";
import type { AuditDoc, AuditMeta } from "@/types/audit";
import { dirService } from "@/services/dirService";
import { apiService, INGEST_EXTENSIONS } from "@/services/apiService";
import { useState } from "react";

export const SideBar = () => {
  const { aberta, alternar } = useSidebar();
  const { currentAudit, setCurrentAudit } = useCurrentAudit();
  const { auditsResumed, setAuditsResumed } = useAuditsResumed();
  const { loadedDocs, setLoadedDocs } = useLoadedDocs();

  const { setOpenDoc } = useOpenDoc();

  const [importando, setImportando] = useState<string>();
  const [importError, setImportError] = useState<string>();

  const importar = async () => {
    if (!currentAudit) return;
    const auditId = currentAudit.meta.id;

    const result = await fileService.shallowOpen({
      filters: [{ name: "Documentos e planilhas", extensions: INGEST_EXTENSIONS }],
    });

    if (result.canceled || !result.filePath) return;

    const fileName = result.fileName || result.filePath;
    setImportError(undefined);
    setImportando(fileName);
    try {
      await apiService.ingest(result.filePath, fileName);

      const auditDoc: AuditDoc = {
        id: crypto.randomUUID(),
        name: result.fileName || "",
      };

      const metaPath = await dirService.auditMetaPath(auditId);
      const docsPath = await dirService.auditDocsPath(auditId);

      const meta: AuditMeta = JSON.parse(await fileService.read(metaPath));
      meta.docs++;
      await fileService.write(metaPath, JSON.stringify(meta));

      const docs: AuditDoc[] = JSON.parse(await fileService.read(docsPath));
      docs.push(auditDoc);
      await fileService.write(docsPath, JSON.stringify(docs));

      // Atualiza a auditoria aberta e a contagem na lista; antes a lista
      // continuava mostrando "00 docs" até o app ser reaberto.
      setCurrentAudit((atual) =>
        atual?.meta.id === auditId
          ? {
              ...atual,
              docs: [...atual.docs, auditDoc],
              meta: { ...atual.meta, docs: atual.meta.docs + 1 },
            }
          : atual,
      );
      setAuditsResumed((lista) =>
        lista.map((a) => (a.id === auditId ? { ...a, docs: a.docs + 1 } : a)),
      );
    } catch (err: unknown) {
      console.error(err);
      setImportError(`${fileName}: ${(err as Error).message}`);
    } finally {
      setImportando(undefined);
    }
  };

  const grupos = agruparPorData(auditsResumed);

  return (
    <aside
      aria-label="Auditorias"
      inert={!aberta}
      className={`
        h-full shrink-0 overflow-hidden bg-razao border-r
        transition-[width,border-color] duration-300 ease-saida
        ${aberta ? "w-68 border-fio" : "w-0 border-transparent"}
      `}
    >
      {/* Largura fixa por dentro: o conteúdo não se reorganiza enquanto a
          barra abre e fecha, só é revelado. */}
      <div className="w-68 h-full flex flex-col">
        <div className="flex items-center gap-2.5 px-4 pt-4 pb-3">
          <Link
            to="/app"
            className="flex items-center gap-2.5 min-w-0 rounded-lg outline-none focus-visible:ring-3 focus-visible:ring-theme/30"
          >
            <Marca />
            <span className="flex flex-col leading-none">
              <span className="font-serif text-[1.4rem] font-medium tracking-[-0.015em]">
                Brain-Docs
              </span>
              <span className="text-details mt-1">auditoria local · rag</span>
            </span>
          </Link>
          <Button
            variant="ghost"
            size="icon-sm"
            className="ml-auto"
            onClick={alternar}
            title="Recolher barra lateral (Ctrl+B)"
            aria-label="Recolher barra lateral"
          >
            <PanelLeftClose />
          </Button>
        </div>

        <div className="px-3 pb-2">
          <NewAuditDialog
            trigger={
              <Button variant="outline" className="w-full justify-start gap-2.5 h-10 px-3">
                <SquarePen className="text-theme" />
                Nova auditoria
              </Button>
            }
          />
        </div>

        <nav aria-label="Auditorias recentes" className="flex-1 min-h-0 overflow-y-auto px-3 pb-3">
          {auditsResumed.length === 0 && (
            <p className="px-2 py-4 text-[13px] leading-relaxed text-grafite">
              Nenhuma auditoria ainda. Crie a primeira para começar a consultar o
              acervo.
            </p>
          )}

          {grupos.map((grupo) => (
            <section key={grupo.rotulo} className="mt-4 first:mt-2">
              <h3 className="text-details px-3 mb-1.5">{grupo.rotulo}</h3>
              <ul className="flex flex-col gap-0.5">
                {grupo.itens.map((a, i) => {
                  const ativa = currentAudit?.meta.id === a.id;
                  return (
                    <li
                      key={a.id}
                      className="animate-surgir"
                      style={{ animationDelay: `${Math.min(i, 8) * 35}ms` }}
                    >
                      <Link
                        to={`/app/${a.id}`}
                        aria-current={ativa ? "page" : undefined}
                        className={`
                          relative flex flex-col gap-0.5 rounded-lg px-3 py-2 outline-none
                          transition-[background-color,box-shadow] duration-200
                          focus-visible:ring-3 focus-visible:ring-theme/30
                          ${ativa ? "bg-white shadow-folha" : "hover:bg-razao-2"}
                        `}
                      >
                        <span
                          aria-hidden
                          className={`
                            absolute left-0 top-2.5 bottom-2.5 w-[3px] rounded-full bg-theme
                            transition-transform duration-300 ease-saida
                            ${ativa ? "scale-y-100" : "scale-y-0"}
                          `}
                        />
                        <span className="text-[13.5px] font-medium truncate">{a.name}</span>
                        <span className="font-mono text-[11px] text-grafite">
                          {quando(a.date, grupo.rotulo === "hoje")} ·{" "}
                          {a.docs} {a.docs === 1 ? "documento" : "documentos"}
                        </span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </nav>

        {currentAudit && (
          <section
            aria-label="Documentos importados"
            className="border-t border-fio px-3 pt-3 pb-2 flex flex-col max-h-[42%] min-h-0"
          >
            <div className="flex items-center justify-between gap-1 pl-3 mb-1.5">
              <h3 className="text-details">
                importados aqui{" "}
                <span className="text-tinta/60">
                  {String(currentAudit.docs.length).padStart(2, "0")}
                </span>
              </h3>
              <Button
                variant="ghost"
                size="xs"
                disabled={!!importando}
                onClick={importar}
                className="text-theme hover:text-theme-forte"
              >
                <Upload />
                Importar
              </Button>
            </div>

            {importError && (
              <div
                role="alert"
                className="mb-2 flex items-start gap-2 rounded-lg border border-erro/25 bg-erro-soft px-2.5 py-2 text-xs text-erro animate-surgir"
              >
                <AlertCircle className="size-3.5 mt-px shrink-0" />
                <p className="min-w-0 flex-1 break-words leading-snug">{importError}</p>
                <button
                  type="button"
                  onClick={() => setImportError(undefined)}
                  aria-label="Fechar aviso"
                  className="shrink-0 rounded hover:bg-erro/10 cursor-pointer"
                >
                  <X className="size-3.5" />
                </button>
              </div>
            )}

            <ul className="flex flex-col gap-px overflow-y-auto min-h-0">
              {currentAudit.docs.map((d) => (
                <li key={d.id} className="animate-surgir">
                  <button
                    type="button"
                    title={d.name}
                    onClick={() => {
                      if (!loadedDocs?.includes(d)) {
                        setLoadedDocs(loadedDocs ? [...loadedDocs, d] : [d]);
                      }
                      setOpenDoc(d);
                      // TO-DO: abrir no visualizador (Etapa 4)
                    }}
                    className="
                      flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left
                      outline-none transition-colors duration-150 cursor-pointer
                      hover:bg-razao-2 focus-visible:ring-3 focus-visible:ring-theme/30
                    "
                  >
                    <TipoArquivo nome={d.name} />
                    <span className="font-mono text-[12px] truncate">{semExtensao(d.name)}</span>
                  </button>
                </li>
              ))}

              {importando && (
                <li className="animate-surgir" aria-live="polite">
                  <div className="flex flex-col gap-1.5 rounded-md bg-white/70 px-2 py-2">
                    <div className="flex items-center gap-2.5">
                      <TipoArquivo nome={importando} />
                      <span className="font-mono text-[12px] truncate">{semExtensao(importando)}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="relative h-[3px] flex-1 overflow-hidden rounded-full bg-razao-2">
                        <span className="absolute inset-y-0 w-2/5 rounded-full bg-theme animate-indeterminado" />
                      </span>
                      <span className="font-mono text-[10.5px] text-grafite">indexando</span>
                    </div>
                  </div>
                </li>
              )}
            </ul>

            {currentAudit.docs.length === 0 && !importando && (
              <p className="px-3 pb-2 pt-0.5 text-xs leading-relaxed text-grafite">
                PDF e TXT entram na busca documental; CSV e JSON, no cálculo
                sobre dados. A busca consulta todo o acervo indexado, não só o
                que foi importado aqui.
              </p>
            )}
          </section>
        )}

        <div className="border-t border-fio px-3 py-2.5 flex items-center gap-2.5">
          <span
            aria-hidden
            className="grid place-items-center size-7 rounded-full bg-tinta text-papel font-mono text-[11px] font-medium"
          >
            I
          </span>
          <span className="text-[13px] truncate">inspector_401</span>
          <div className="ml-auto flex">
            <Button variant="ghost" size="icon-sm" title="Configurações" aria-label="Configurações">
              <Settings />
            </Button>
            <Button variant="ghost" size="icon-sm" title="Ajuda" aria-label="Ajuda">
              <HelpCircle />
            </Button>
          </div>
        </div>
      </div>
    </aside>
  );
};

const TABULARES = ["csv", "json"];

const extensao = (nome: string) => nome.split(".").pop()?.toLowerCase() ?? "";

const semExtensao = (nome: string) => nome.replace(/\.[^.]+$/, "");

/**
 * Selo do tipo de arquivo. Distingue o que vai para a busca documental
 * (PDF/TXT) do que vai para o cálculo sobre dados (CSV/JSON): as duas rotas
 * do backend tratam esses arquivos de formas diferentes.
 */
const TipoArquivo = ({ nome }: { nome: string }) => {
  const ext = extensao(nome);
  const tabular = TABULARES.includes(ext);
  const Icone = tabular ? Table2 : FileText;

  return (
    <span
      className={`
        flex items-center gap-1 shrink-0 rounded-[5px] border px-1 py-px
        font-mono text-[9.5px] font-medium uppercase tracking-wide
        ${tabular ? "border-theme/25 bg-theme-soft text-theme" : "border-fio bg-white text-grafite"}
      `}
    >
      <Icone className="size-3" strokeWidth={1.75} />
      {ext || "?"}
    </span>
  );
};

const DIA_MS = 24 * 60 * 60 * 1000;

const inicioDoDia = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();

/** Agrupa as auditorias por quando foram criadas, mais recentes primeiro. */
const agruparPorData = (audits: AuditMeta[]) => {
  const hoje = inicioDoDia(new Date());
  const rotulos = ["hoje", "ontem", "últimos 7 dias", "anteriores"] as const;
  const grupos = new Map<string, AuditMeta[]>();

  [...audits]
    .sort((a, b) => b.date.getTime() - a.date.getTime())
    .forEach((a) => {
      const dias = Math.round((hoje - inicioDoDia(a.date)) / DIA_MS);
      const rotulo = dias <= 0 ? rotulos[0] : dias === 1 ? rotulos[1] : dias < 7 ? rotulos[2] : rotulos[3];
      grupos.set(rotulo, [...(grupos.get(rotulo) ?? []), a]);
    });

  return rotulos
    .filter((r) => grupos.has(r))
    .map((rotulo) => ({ rotulo, itens: grupos.get(rotulo)! }));
};

const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];

/** Hora para as de hoje; dia e mês (e ano, se outro) para as demais. */
const quando = (date: Date, hoje: boolean) => {
  if (hoje) {
    return date.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  }
  const dia = `${String(date.getDate()).padStart(2, "0")} ${MESES[date.getMonth()]}`;
  return date.getFullYear() === new Date().getFullYear() ? dia : `${dia} ${date.getFullYear()}`;
};
