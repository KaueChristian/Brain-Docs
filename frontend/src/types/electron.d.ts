import type {
  OpenFileOptions,
  OpenFileResult,
  SaveFileOptions,
  SaveFileResult,
  ShallowOpenFileResult,
  ShallowOpenManyResult,
} from "./files";

export {};

/** Estado do backend gerenciado pelo processo principal (electron/backend.ts). */
interface BackendInfo {
  state: "starting" | "ready" | "failed" | "stopped";
  owned: boolean;
  message?: string;
  logPath?: string;
}

interface ElectronAPI {
  files: {
    open(options?: OpenFileOptions): Promise<OpenFileResult>;
    
    shallowOpen(options?: OpenFileOptions): Promise<ShallowOpenFileResult>;

    shallowOpenMany(options?: OpenFileOptions): Promise<ShallowOpenManyResult>;

    save(options: SaveFileOptions): Promise<SaveFileResult>;

    /** Imprime a página atual em PDF (CSS de impressão) e grava onde o usuário escolher. */
    savePdf(options?: { defaultName?: string }): Promise<SaveFileResult>;

    read(filePath: string): Promise<string>;

    readBytes(filePath: string): Promise<Uint8Array<ArrayBuffer>>;

    write(filePath: string, content: string): Promise<void>;
  };

  dirs: {
    mkdir(directoryPath: string): Promise<void>;

    rmAuditDir(auditId: string): Promise<void>;

    dataDir():  Promise<string>;

    auditsDir():  Promise<string>;

    auditDir(auditId: string):  Promise<string>;

    auditMetaPath(auditId: string):  Promise<string>;

    auditDocsPath(auditId: string):  Promise<string>;

    rmConversa(auditId: string, conversaId: string): Promise<void>;

    conversasIndicePath(auditId: string): Promise<string>;

    conversasDir(auditId: string): Promise<string>;

    conversaPath(auditId: string, conversaId: string): Promise<string>;

    auditDocsDir(auditId: string):  Promise<string>;

    generalDataPath():  Promise<string>;
  };

  backend: {
    status(): Promise<BackendInfo>;
  };
}

declare global {
  interface Window {
    electron: ElectronAPI;
  }
}
