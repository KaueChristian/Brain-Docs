import type {
  OpenFileOptions,
  OpenFileResult,
  SaveFileOptions,
  SaveFileResult,
  ShallowOpenFileResult,
  ShallowOpenManyResult,
} from "@/types/files";

export const fileService = {
  open(options?: OpenFileOptions): Promise<OpenFileResult> {
    return window.electron.files.open(options);
  },

  shallowOpen(options?: OpenFileOptions): Promise<ShallowOpenFileResult> {
    return window.electron.files.shallowOpen(options);
  },

  shallowOpenMany(options?: OpenFileOptions): Promise<ShallowOpenManyResult> {
    return window.electron.files.shallowOpenMany(options);
  },

  save(options: SaveFileOptions): Promise<SaveFileResult> {
    return window.electron.files.save(options);
  },

  /**
   * Grava a página atual como PDF. Fora do Electron (Vite aberto num navegador)
   * não há essa ponte: cai na impressão do navegador, que oferece "Salvar como PDF".
   */
  async savePdf(defaultName: string): Promise<SaveFileResult> {
    if (!window.electron?.files.savePdf) {
      window.print();
      return { canceled: false };
    }
    return window.electron.files.savePdf({ defaultName });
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