export const dirService = {
  mkdir(directoryPath: string): Promise<void> {
    return window.electron.dirs.mkdir(directoryPath);
  },

  rmAuditDir(auditId: string): Promise<void> {
    return window.electron.dirs.rmAuditDir(auditId);
  },

  dataDir(): Promise<string> {
    return window.electron.dirs.dataDir();
  },

  auditsDir(): Promise<string> {
    return window.electron.dirs.auditsDir();
  },

  auditDir(auditId: string): Promise<string> {
    return window.electron.dirs.auditDir(auditId);
  },

  auditMetaPath(auditId: string): Promise<string> {
    return window.electron.dirs.auditMetaPath(auditId);
  },

  auditDocsPath(auditId: string): Promise<string> {
    return window.electron.dirs.auditDocsPath(auditId);
  },

  rmConversa(auditId: string, conversaId: string): Promise<void> {
    return window.electron.dirs.rmConversa(auditId, conversaId);
  },

  conversasIndicePath(auditId: string): Promise<string> {
    return window.electron.dirs.conversasIndicePath(auditId);
  },

  conversasDir(auditId: string): Promise<string> {
    return window.electron.dirs.conversasDir(auditId);
  },

  conversaPath(auditId: string, conversaId: string): Promise<string> {
    return window.electron.dirs.conversaPath(auditId, conversaId);
  },

  auditDocsDir(auditId: string): Promise<string> {
    return window.electron.dirs.auditDocsDir(auditId);
  },

  generalDataPath(): Promise<string> {
    return window.electron.dirs.generalDataPath();
  }
};