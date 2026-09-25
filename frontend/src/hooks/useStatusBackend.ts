import { useEffect, useState } from "react";
import { apiService, type InfoBackend } from "@/services/apiService";

export type StatusBackend = "verificando" | "online" | "offline";

// Cada checagem é uma linha no log do uvicorn; 60s é o bastante para o
// indicador não mentir por muito tempo sem encher o terminal.
const INTERVALO_MS = 60_000;

/**
 * Estado real do backend local e o modelo que ele está usando, no lugar do
 * "ONLINE" e do "llama3.1" fixos no JSX que existiam antes. Confere ao abrir,
 * a cada 60s com a janela visível e sempre que ela volta ao foco (o caso
 * típico: o usuário subiu o uvicorn em outra janela e voltou).
 */
export const useStatusBackend = (): { status: StatusBackend; info?: InfoBackend } => {
  const [status, setStatus] = useState<StatusBackend>("verificando");
  const [info, setInfo] = useState<InfoBackend>();

  useEffect(() => {
    let ativo = true;
    const conferir = () =>
      apiService.status().then((resposta) => {
        if (!ativo) return;
        setStatus(resposta ? "online" : "offline");
        if (resposta) setInfo(resposta);
      });

    conferir();
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") conferir();
    }, INTERVALO_MS);
    window.addEventListener("focus", conferir);
    return () => {
      ativo = false;
      window.clearInterval(timer);
      window.removeEventListener("focus", conferir);
    };
  }, []);

  return { status, info };
};
