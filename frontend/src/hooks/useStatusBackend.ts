import { useEffect, useState } from "react";
import { apiService, type InfoBackend } from "@/services/apiService";

export type StatusBackend = "verificando" | "iniciando" | "online" | "offline";

// Cada checagem é uma linha no log do uvicorn; 60s é o bastante para o
// indicador não mentir por muito tempo sem encher o terminal.
const INTERVALO_ONLINE_MS = 60_000;
// Fora do ar não há log para encher, e o backend levanta em ~30s: conferir a
// cada 2s faz a tela virar "Online" assim que ele responde, não até 1min depois.
const INTERVALO_OFFLINE_MS = 2_000;
// O processo principal sabe na hora que o backend caiu; perguntar a ele é um IPC
// local (sem requisição HTTP, sem linha no log) e evita o selo "Online" mentir
// por até 60s depois de uma queda.
const INTERVALO_CASCA_MS = 2_000;

/**
 * Estado real do backend local e o modelo que ele está usando, no lugar do
 * "ONLINE" e do "llama3.1" fixos no JSX que existiam antes. Confere ao abrir,
 * periodicamente com a janela visível e sempre que ela volta ao foco.
 *
 * No Electron o processo principal sobe o uvicorn (electron/backend.ts); quando
 * a API ainda não responde, ele diz se o backend está iniciando ou por que
 * falhou, e a mensagem vira o `detalhe` do selo.
 */
export const useStatusBackend = (): {
  status: StatusBackend;
  info?: InfoBackend;
  detalhe?: string;
} => {
  const [status, setStatus] = useState<StatusBackend>("verificando");
  const [info, setInfo] = useState<InfoBackend>();
  const [detalhe, setDetalhe] = useState<string>();

  useEffect(() => {
    let ativo = true;
    let timer: number | undefined;
    let online = false;

    const conferir = async () => {
      const resposta = await apiService.status();
      if (!ativo) return;

      online = resposta !== null;
      if (resposta) {
        setStatus("online");
        setInfo(resposta);
        setDetalhe(undefined);
      } else {
        // `window.electron` não existe no `dev:web` (navegador puro).
        const casca = await window.electron?.backend?.status().catch(() => undefined);
        if (!ativo) return;
        setStatus(casca?.state === "starting" ? "iniciando" : "offline");
        setDetalhe(casca?.message);
      }
      agendar(resposta ? INTERVALO_ONLINE_MS : INTERVALO_OFFLINE_MS);
    };

    const agendar = (ms: number) => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        if (document.visibilityState === "visible") void conferir();
        else agendar(ms);
      }, ms);
    };

    const vigiarCasca = window.setInterval(() => {
      if (!online || document.visibilityState !== "visible") return;
      window.electron?.backend
        ?.status()
        .then((casca) => {
          if (casca.state === "failed" || casca.state === "stopped") void conferir();
        })
        .catch(() => undefined);
    }, INTERVALO_CASCA_MS);

    void conferir();
    const aoFocar = () => void conferir();
    window.addEventListener("focus", aoFocar);
    return () => {
      ativo = false;
      window.clearTimeout(timer);
      window.clearInterval(vigiarCasca);
      window.removeEventListener("focus", aoFocar);
    };
  }, []);

  return { status, info, detalhe };
};
