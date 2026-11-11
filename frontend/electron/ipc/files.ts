import { BrowserWindow, dialog, ipcMain } from "electron";
import fs from "fs/promises";
import path from "path";

export const registerFileHandlers = () => {
  ipcMain.handle("files:open", async (_, options = {}) => {
    const result = await dialog.showOpenDialog({
      properties: ["openFile"],
      filters: options.filters,
    });

    if (result.canceled || result.filePaths.length === 0) {
      return {
        canceled: true,
      };
    }

    const filePath = result.filePaths[0];
    const content = await fs.readFile(filePath, "utf-8");

    return {
      canceled: false,
      filePath,
      fileName: path.basename(filePath),
      content,
    };
  });

  ipcMain.handle("files:shallowOpen", async (_, options = {}) => {
    const result = await dialog.showOpenDialog({
      properties: ["openFile"],
      filters: options.filters,
    });

    if (result.canceled || result.filePaths.length === 0) {
      return {
        canceled: true,
      };
    }

    const filePath = result.filePaths[0];

    const stats = await fs.stat(filePath);

    return {
      canceled: false,
      filePath,
      fileName: path.basename(filePath),
      extension: path.extname(filePath),
      size: stats.size,
      createdAt: stats.birthtime,
      updatedAt: stats.mtime,
    };
  });

  // Vários arquivos de uma vez (importação em lote). Devolve a lista na ordem
  // em que o usuário os selecionou; `canceled` com lista vazia se fechar o diálogo.
  ipcMain.handle("files:shallowOpenMany", async (_, options = {}) => {
    const result = await dialog.showOpenDialog({
      properties: ["openFile", "multiSelections"],
      filters: options.filters,
    });

    if (result.canceled || result.filePaths.length === 0) {
      return { canceled: true, files: [] };
    }

    const files = await Promise.all(
      result.filePaths.map(async (filePath) => {
        const stats = await fs.stat(filePath);
        return {
          filePath,
          fileName: path.basename(filePath),
          extension: path.extname(filePath),
          size: stats.size,
          createdAt: stats.birthtime,
          updatedAt: stats.mtime,
        };
      }),
    );

    return { canceled: false, files };
  });

  ipcMain.handle("files:save", async (_, options) => {
    const result = await dialog.showSaveDialog({
      defaultPath: options.defaultName,
      filters: options.filters,
    });

    if (result.canceled || !result.filePath) {
      return {
        canceled: true,
      };
    }

    await fs.writeFile(result.filePath, options.content, "utf-8");

    return {
      canceled: false,
      filePath: result.filePath,
    };
  });

  // Laudo da consulta (Etapa 2): imprime a PRÓPRIA página em PDF. O que sai no
  // papel é decidido pelo CSS de impressão (`@media print` em App.css), que
  // esconde a interface e mostra só a cópia do laudo montada para isso. O
  // usuário escolhe o destino antes, enquanto a cópia já está na página.
  ipcMain.handle("files:savePdf", async (event, options: { defaultName?: string } = {}) => {
    const janela = BrowserWindow.fromWebContents(event.sender);
    const opcoes = {
      defaultPath: options.defaultName,
      filters: [{ name: "PDF", extensions: ["pdf"] }],
    };
    const result = janela
      ? await dialog.showSaveDialog(janela, opcoes)
      : await dialog.showSaveDialog(opcoes);

    if (result.canceled || !result.filePath) {
      return { canceled: true };
    }

    // A margem da folha é pintada com a cor de fundo da JANELA (no tema escuro,
    // `#212322`, ver main.ts), não com o CSS da página: branco só enquanto imprime.
    const fundo = janela?.getBackgroundColor();
    janela?.setBackgroundColor("#ffffff");
    let pdf: Buffer;
    try {
      pdf = await event.sender.printToPDF({
        printBackground: true,
        preferCSSPageSize: true,
      });
    } finally {
      if (janela && fundo) janela.setBackgroundColor(fundo);
    }
    await fs.writeFile(result.filePath, pdf);

    return { canceled: false, filePath: result.filePath };
  });

  ipcMain.handle("files:read", async (_, filePath: string) => {
    return await fs.readFile(filePath, "utf-8");
  });

  // Binário (PDF): ler como utf-8 corromperia os bytes.
  ipcMain.handle("files:readBytes", async (_, filePath: string) => {
    return new Uint8Array(await fs.readFile(filePath));
  });

  ipcMain.handle(
    "files:write",
    async (_, filePath: string, content: string) => {
      await fs.writeFile(filePath, content, "utf-8");
    },
  );
};
