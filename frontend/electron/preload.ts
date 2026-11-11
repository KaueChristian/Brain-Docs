import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("electron", {
  files: {
    open: (options = {}) => ipcRenderer.invoke("files:open", options),

    shallowOpen: (options = {}) => ipcRenderer.invoke("files:shallowOpen", options),

    shallowOpenMany: (options = {}) =>
      ipcRenderer.invoke("files:shallowOpenMany", options),

    save: (options: {
      content: string;
      defaultName?: string;
      filters?: {
        name: string;
        extensions: string[];
      }[];
    }) => ipcRenderer.invoke("files:save", options),

    savePdf: (options: { defaultName?: string } = {}) =>
      ipcRenderer.invoke("files:savePdf", options),

    read: (filePath: string) => ipcRenderer.invoke("files:read", filePath),

    readBytes: (filePath: string) =>
      ipcRenderer.invoke("files:readBytes", filePath),

    write: (filePath: string, content: string) =>
      ipcRenderer.invoke("files:write", filePath, content),
  },
  dirs: {
    mkdir: (directoryPath: string) =>
      ipcRenderer.invoke("dirs:mkdir", directoryPath),

    rmAuditDir: (auditId: string) =>
      ipcRenderer.invoke("dirs:rmAuditDir", auditId),

    dataDir: () => ipcRenderer.invoke("dirs:dataDir"),

    auditsDir: () => ipcRenderer.invoke("dirs:auditsDir"),

    auditDir: (auditId: string) => ipcRenderer.invoke("dirs:auditDir", auditId),

    auditMetaPath: (auditId: string) =>
      ipcRenderer.invoke("dirs:auditMetaPath", auditId),

    auditDocsPath: (auditId: string) =>
      ipcRenderer.invoke("dirs:auditDocsPath", auditId),

    rmConversa: (auditId: string, conversaId: string) =>
      ipcRenderer.invoke("dirs:rmConversa", auditId, conversaId),

    conversasIndicePath: (auditId: string) =>
      ipcRenderer.invoke("dirs:conversasIndicePath", auditId),

    conversasDir: (auditId: string) =>
      ipcRenderer.invoke("dirs:conversasDir", auditId),

    conversaPath: (auditId: string, conversaId: string) =>
      ipcRenderer.invoke("dirs:conversaPath", auditId, conversaId),

    auditDocsDir: (auditId: string) =>
      ipcRenderer.invoke("dirs:auditDocsDir", auditId),

    generalDataPath: () => ipcRenderer.invoke("dirs:generalDataPath"),
  },
  backend: {
    status: () => ipcRenderer.invoke("backend:status"),
  },
});
