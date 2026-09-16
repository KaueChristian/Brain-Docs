import { useAuditsResumed } from "@/context/AuditsResumedContext";
import { useOpenDoc } from "@/context/OpenFileContext";
import {
  Ellipsis,
  File,
  HelpCircle,
  Plus,
  Settings,
  Upload,
  User,
} from "lucide-react";
import { Link } from "react-router-dom";
import logo from "@/assets/logo_lineart_white.png";
import { NewAuditDialog } from "./home/NewAuditDialog";
import { Button } from "@/components/ui/button";
import { useLoadedDocs } from "@/context/LoadedDocsContext";
import { useCurrentAudit } from "@/context/CurrentAuditContext";
import { fileService } from "@/services/fileService";
import type { AuditDoc, AuditMeta } from "@/types/audit";
import { dirService } from "@/services/dirService";

export const SideBar = () => {
  const { currentAudit } = useCurrentAudit();
  const { auditsResumed } = useAuditsResumed();
  const { loadedDocs, setLoadedDocs } = useLoadedDocs();

  const { setOpenDoc } = useOpenDoc();

  return (
    <aside className="h-full border-r bg-neutral-200 flex flex-col border-neutral-400">
      <div className="p-3 flex flex-col gap-2 border-b border-neutral-400">
        <Link to={"/app"} className="flex gap-2 items-center">
          <img src={logo} alt="" className="invert h-10" />
          <h1 className="text-2xl">Brain-Docs</h1>
        </Link>
        {/* TO-DO: IMPLEMENT SEARCH <Button> <Search /> </Button> */}
        <p className="text-details">sistema de auditoria rag • v2.0</p>
      </div>
      <div className="flex flex-col p-3 gap-3 flex-1">
        <NewAuditDialog
          trigger={
            <Button variant="outline">
              <Plus />
              Nova Auditoria
            </Button>
          }
        />

        {auditsResumed.length > 0 && (
          <div className="flex justify-between text-details">
            <p>auditorias recentes</p>
            <p>{String(auditsResumed.length).padStart(2, "0")}</p>
          </div>
        )}
        {auditsResumed
          .sort((a, b) => b.date.getTime() - a.date.getTime())
          .map((a) => (
            <Link
              to={`/app/${a.id}`}
              key={a.id}
              className={`
                p-2 rounded 
                ${
                  currentAudit?.meta.id == a.id
                    ? "bg-neutral-100 cursor-auto"
                    : "hover:bg-neutral-300"
                }
              `}
              style={{
                boxShadow:
                  currentAudit?.meta.id == a.id
                    ? "16px 0 0 -14px var(--color-theme) inset"
                    : "",
              }}
            >
              <p>{a.name}</p>
              <p className="text-details">
                {recentAuditsFormatDate(a.date)} •{" "}
                {String(a.docs).padStart(2, "0")} docs
              </p>
            </Link>
          ))}
      </div>
      {currentAudit && (
        <div className="flex flex-col gap-2 border-t border-neutral-400 p-3 h-64">
          <div className="flex justify-between items-center gap-1">
            <p className="text-details">acervo da auditoria</p>
            <Button
              variant={"ghost"}
              size={"xs"}
              onClick={async () => {
                const result = await fileService.shallowOpen({
                  filters: [
                    { name: "Documentos", extensions: ["pdf", "txt", "md", "docx"] },
                    { name: "Todos os arquivos", extensions: ["*"] },
                  ],
                });

                if (result.canceled) return;

                try {
                  const res = await fetch("http://localhost:8000/api/ingest", {
                    method: "POST",
                    body: JSON.stringify({
                      filePath: result.filePath,
                    }),
                  });
                  const data = await res.json();
                  if (!res.ok) throw new Error(data.detail || "Erro na ingestão");

                  const auditDoc: AuditDoc = {
                    id: crypto.randomUUID(),
                    name: result.fileName || ""
                  };

                  const metaPath = await dirService.auditMetaPath(currentAudit.meta.id);
                  const docsPath = await dirService.auditDocsPath(currentAudit.meta.id);

                  const meta: AuditMeta = JSON.parse(await fileService.read(metaPath));
                  meta.docs++;
                  await fileService.write(metaPath, JSON.stringify(meta));

                  const docs: AuditDoc[] = JSON.parse(await fileService.read(docsPath));
                  docs.push(auditDoc);
                  await fileService.write(docsPath, JSON.stringify(docs));

                  currentAudit.docs.push(auditDoc);
                  
                } catch (err: unknown) {
                  console.error(err);
                }
              }}
            >
              <Upload />
              Importar
            </Button>
            <input
              type="file"
              multiple
              id="file-import-input"
              className="absolute -top-1 -left-1 h-px w-px"
            />
          </div>
          <ul
            className="flex flex-col overflow-auto gap-2
          "
          >
            {currentAudit.docs.map((d) => (
              <li
                key={d.id}
                onClick={() => {
                  if (!loadedDocs?.includes(d)) {
                    setLoadedDocs(loadedDocs ? [...loadedDocs, d] : [d]);
                  }
                  setOpenDoc(d);
                }}
                className="
                  p-1 flex items-center gap-1 cursor-pointer bg-neutral-100
                  hover:bg-neutral-200 border-neutral-300 border rounded-sm w-full group"
              >
                <File className="h-4" />
                <p className="text-sm overflow-hidden text-ellipsis w-32" title={d.name}>{d.name}</p>
                <button
                  className="ml-auto hidden group-hover:block hover:text-neutral-500 cursor-pointer"
                  onClick={(e) => {
                    e.stopPropagation();
                    alert("docs options");
                    // TO-DO: IMPLEMENT DOC OPTIONS
                  }}
                >
                  <Ellipsis className="h-4" />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="h-fit border-t flex gap-1 p-3 items-center border-neutral-400">
        <button className="p-2 hover:bg-neutral-300 rounded cursor-pointer">
          <Settings className="h-4 w-4" />
        </button>
        <button className="p-2 hover:bg-neutral-300 rounded cursor-pointer">
          <User className="h-4 w-4" />
        </button>
        <button className="p-2 hover:bg-neutral-300 rounded cursor-pointer">
          <HelpCircle className="h-4 w-4" />
        </button>
        <p className="ml-auto text-details">inspector_401</p>
      </div>
    </aside>
  );
};

const recentAuditsFormatDate = (date: Date) => {
  const now = new Date();

  if (
    date.getDate() === now.getDate() &&
    date.getMonth() === now.getMonth() &&
    date.getFullYear() === now.getFullYear()
  )
    return "hoje";

  const months = [
    "jan",
    "fev",
    "mar",
    "abr",
    "mai",
    "jun",
    "jul",
    "ago",
    "set",
    "out",
    "nov",
    "dez",
  ];

  const day = String(date.getDate()).padStart(2, "0");
  const month = months[date.getMonth()];

  if (date.getFullYear() === now.getFullYear()) {
    return `${day} ${month}`;
  }

  return `${day} ${month} - ${date.getFullYear()}`;
};
