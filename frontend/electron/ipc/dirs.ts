import { app, ipcMain } from "electron";
import fs from "fs/promises";
import path from "path";

const getDataDirectory = () => {
  if (process.env.ELECTRON_DEV == "true") {
    return path.resolve(import.meta.dirname, "../../data");
  }

  return path.join(app.getPath("userData"), "data");
};

const getAuditsDirectory = () => {
  return path.join(getDataDirectory(), "user_data", "audits");
};

export const registerDirHandlers = () => {
  ipcMain.handle("dirs:mkdir", async (_, directoryPath: string) => {
    await fs.mkdir(directoryPath, {
      recursive: true,
    });
  });

  ipcMain.handle("dirs:rmAuditDir", async (_, auditId: string) => {
    if (!auditId) throw new Error("Audit ID is required to remove directory");
    const auditDirPath = path.join(getAuditsDirectory(), auditId);
    await fs.rm(auditDirPath, { recursive: true, force: true });
  });

  ipcMain.handle("dirs:dataDir", () => {
    return getDataDirectory();
  });

  ipcMain.handle("dirs:auditsDir", () => {
    return getAuditsDirectory();
  });

  ipcMain.handle("dirs:auditDir", (_, auditId: string) => {
    return path.join(getAuditsDirectory(), auditId);
  });

  ipcMain.handle("dirs:auditMetaPath", (_, auditId: string) => {
    return path.join(getAuditsDirectory(), auditId, "meta.json");
  });

  ipcMain.handle("dirs:auditDocsPath", (_, auditId: string) => {
    return path.join(getAuditsDirectory(), auditId, "docs.json");
  });

  ipcMain.handle("dirs:auditContPath", (_, auditId: string) => {
    return path.join(getAuditsDirectory(), auditId, "cont.json");
  });

  ipcMain.handle("dirs:auditDocsDir", (_, auditId: string) => {
    return path.join(getAuditsDirectory(), auditId, "docs");
  });

  ipcMain.handle("dirs:generalDataPath", () => {
    return path.join(getAuditsDirectory(), "general.json");
  });
};
