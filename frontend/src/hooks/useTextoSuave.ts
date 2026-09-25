import { useEffect, useRef, useState } from "react";

const reduzMovimento = () =>
  typeof window !== "undefined" &&
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * Revela o texto em streaming em ritmo contínuo em vez de aos saltos.
 *
 * O Ollama entrega o parecer em rajadas (~4 eventos/s com poucos caracteres
 * cada); mostrar cada rajada assim que chega faz o texto "engasgar". Aqui o
 * texto visível persegue o recebido a cada quadro, andando mais rápido quanto
 * maior o atraso — o fluxo fica fluido e nunca fica mais que alguns quadros
 * atrás do que o modelo já escreveu. Não inventa nem adianta texto: só
 * suaviza a exibição do que já chegou.
 */
export const useTextoSuave = (alvo: string): string => {
  const [visivel, setVisivel] = useState(0);
  const alvoRef = useRef(alvo);
  const [semAnimacao] = useState(reduzMovimento);

  useEffect(() => {
    alvoRef.current = alvo;
  }, [alvo]);

  useEffect(() => {
    if (semAnimacao) return;

    let quadro = 0;
    let acumulado = 0;
    let mostrado = 0;

    const passo = () => {
      const total = alvoRef.current.length;
      const falta = total - acumulado;
      if (falta > 0) {
        acumulado += Math.max(0.6, falta * 0.09);
        const inteiro = Math.min(total, Math.floor(acumulado));
        if (inteiro !== mostrado) {
          mostrado = inteiro;
          setVisivel(inteiro);
        }
      }
      quadro = requestAnimationFrame(passo);
    };

    quadro = requestAnimationFrame(passo);
    return () => cancelAnimationFrame(quadro);
  }, [semAnimacao]);

  return semAnimacao ? alvo : alvo.slice(0, visivel);
};
