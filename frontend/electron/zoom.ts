import type { BrowserWindow } from "electron";

/**
 * Zoom da interface pelo teclado (Ctrl + / Ctrl - / Ctrl 0) e por Ctrl + roda.
 *
 * Antes dependia do menu padrão do Electron, cujo "aumentar" é Ctrl+Plus — no
 * teclado ABNT isso pede Shift, Ctrl+= não fazia nada e o teclado numérico
 * também não. Com a barra de menu escondida, o usuário ficava sem zoom (pedido
 * do autor: atrapalhou a apresentação na faculdade). Tratado aqui pelo código
 * da tecla, que independe do layout. O Chromium lembra o nível por origem, então
 * ele sobrevive a fechar e abrir o app; Ctrl+0 volta a 100%.
 */
const PASSO = 0.5; // ~10% por toque
const MINIMO = -3; // ~58%
const MAXIMO = 4; //  ~207%

export const registrarZoom = (janela: BrowserWindow) => {
  const conteudo = janela.webContents;
  const ajustar = (delta: number | null) => {
    const nivel = delta === null ? 0 : conteudo.getZoomLevel() + delta;
    conteudo.setZoomLevel(Math.min(MAXIMO, Math.max(MINIMO, nivel)));
  };

  conteudo.on("before-input-event", (evento, tecla) => {
    if (tecla.type !== "keyDown" || !(tecla.control || tecla.meta) || tecla.alt) return;

    if (["Equal", "NumpadAdd"].includes(tecla.code) || tecla.key === "+") ajustar(PASSO);
    else if (["Minus", "NumpadSubtract"].includes(tecla.code) || tecla.key === "-") ajustar(-PASSO);
    else if (["Digit0", "Numpad0"].includes(tecla.code)) ajustar(null);
    else return;

    evento.preventDefault();
  });

  // Ctrl + roda do mouse.
  conteudo.on("zoom-changed", (_evento, direcao) => ajustar(direcao === "in" ? PASSO : -PASSO));
};
