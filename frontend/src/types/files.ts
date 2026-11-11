export interface FileFilter {
  name: string;
  extensions: string[];
}

export interface OpenFileOptions {
  filters?: FileFilter[];
}

export interface OpenFileResult {
  canceled: boolean;
  filePath?: string;
  fileName?: string;
  content?: string;
}

export interface ShallowOpenFileResult {
  canceled: boolean;
  filePath?: string;
  fileName?: string;
  extension: string;
  size: number;
  createdAt: Date;
  updatedAt: Date;
}

export interface ShallowFileInfo {
  filePath: string;
  fileName: string;
  extension: string;
  size: number;
  createdAt: Date;
  updatedAt: Date;
}

/** Seleção de vários arquivos de uma vez (`canceled` ⇒ `files` vazio). */
export interface ShallowOpenManyResult {
  canceled: boolean;
  files: ShallowFileInfo[];
}

export interface SaveFileOptions {
  content: string;
  defaultName?: string;
  filters?: FileFilter[];
}

export interface SaveFileResult {
  canceled: boolean;
  filePath?: string;
}