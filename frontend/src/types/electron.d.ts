import type {
  OpenFileOptions,
  OpenFileResult,
  SaveFileOptions,
  SaveFileResult,
  ShallowOpenFileResult,
} from "./files";

export {};

interface ElectronAPI {
  files: {
    open(options?: OpenFileOptions): Promise<OpenFileResult>;
    
    shallowOpen(options?: OpenFileOptions): Promise<ShallowOpenFileResult>;

    save(options: SaveFileOptions): Promise<SaveFileResult>;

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

    auditContPath(auditId: string):  Promise<string>;

    auditDocsDir(auditId: string):  Promise<string>;

    generalDataPath():  Promise<string>;
  };
}

declare global {
  interface Window {
    electron: ElectronAPI;
  }
}
