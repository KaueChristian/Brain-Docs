import { app, ipcMain } from "electron";
import fs from "fs/promises";
import path from "path";
import { migrarAuditorias, validarId } from "../conversas";

const getDataDirectory = () => {
  if (process.env.ELECTRON_DEV == "true") {
    return path.resolve(import.meta.dirname, "../../data");
  }

  return path.join(app.getPath("userData"), "data");
};

const getAuditsDirectory = () => {
  return path.join(getDataDirectory(), "user_data", "audits");
};

/**
 * No modo dev os dados ficam em `data/` do repositório, onde `general.json`
 * já existe versionado. No app empacotado eles ficam em `userData`, que começa
 * vazio: sem o índice, criar a primeira auditoria falhava com ENOENT e o
 * diálogo simplesmente não fechava.
 */
export const ensureDataDirs = async () => {
  await fs.mkdir(getAuditsDirectory(), { recursive: true });

  const generalPath = path.join(getAuditsDirectory(), "general.json");
  try {
    await fs.access(generalPath);
  } catch {
    await fs.writeFile(
      generalPath,
      JSON.stringify({ username: "Inspector_401", audits: [] }),
      "utf-8",
    );
  }

  // Auditorias do formato antigo (uma conversa em `cont.json`) viram pastas de
  // conversas antes de a tela abrir.
  await migrarAuditorias(getAuditsDirectory());
};

const auditDir = (auditId: string) => path.join(getAuditsDirectory(), validarId(auditId, "Auditoria"));

export const registerDirHandlers = () => {
  ipcMain.handle("dirs:mkdir", async (_, directoryPath: string) => {
    await fs.mkdir(directoryPath, {
      recursive: true,
    });
  });

  ipcMain.handle("dirs:rmAuditDir", async (_, auditId: string) => {
    if (!auditId) throw new Error("Audit ID is required to remove directory");
    await fs.rm(auditDir(auditId), { recursive: true, force: true });
  });

  ipcMain.handle("dirs:rmConversa", async (_, auditId: string, conversaId: string) => {
    await fs.rm(path.join(auditDir(auditId), "conversas", `${validarId(conversaId, "Conversa")}.json`), {
      force: true,
    });
  });

  ipcMain.handle("dirs:dataDir", () => {
    return getDataDirectory();
  });

  ipcMain.handle("dirs:auditsDir", () => {
    return getAuditsDirectory();
  });

  ipcMain.handle("dirs:auditDir", (_, auditId: string) => {
    return auditDir(auditId);
  });

  ipcMain.handle("dirs:auditMetaPath", (_, auditId: string) => {
    return path.join(auditDir(auditId), "meta.json");
  });

  ipcMain.handle("dirs:auditDocsPath", (_, auditId: string) => {
    return path.join(auditDir(auditId), "docs.json");
  });

  ipcMain.handle("dirs:conversasIndicePath", (_, auditId: string) => {
    return path.join(auditDir(auditId), "conversas.json");
  });

  ipcMain.handle("dirs:conversasDir", (_, auditId: string) => {
    return path.join(auditDir(auditId), "conversas");
  });

  ipcMain.handle("dirs:conversaPath", (_, auditId: string, conversaId: string) => {
    return path.join(auditDir(auditId), "conversas", `${validarId(conversaId, "Conversa")}.json`);
  });

  ipcMain.handle("dirs:auditDocsDir", (_, auditId: string) => {
    return path.join(auditDir(auditId), "docs");
  });

  ipcMain.handle("dirs:generalDataPath", () => {
    return path.join(getAuditsDirectory(), "general.json");
  });
};
