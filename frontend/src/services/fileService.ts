import type {
  OpenFileOptions,
  OpenFileResult,
  SaveFileOptions,
  SaveFileResult,
  ShallowOpenFileResult,
} from "@/types/files";

export const fileService = {
  open(options?: OpenFileOptions): Promise<OpenFileResult> {
    return window.electron.files.open(options);
  },

  shallowOpen(options?: OpenFileOptions): Promise<ShallowOpenFileResult> {
    return window.electron.files.shallowOpen(options);
  },

  save(options: SaveFileOptions): Promise<SaveFileResult> {
    return window.electron.files.save(options);
  },

  read(filePath: string): Promise<string> {
    return window.electron.files.read(filePath);
  },

  readBytes(filePath: string): Promise<Uint8Array<ArrayBuffer>> {
    return window.electron.files.readBytes(filePath);
  },

  write(filePath: string, content: string): Promise<void> {
    return window.electron.files.write(filePath, content);
  },
};