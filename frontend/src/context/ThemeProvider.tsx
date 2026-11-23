import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { CHAVE_TEMA, ThemeContext, type ModoTema, type Tema } from "./themeContext";

const lerEscolha = (): Tema | null => {
  try {
    const salvo = localStorage.getItem(CHAVE_TEMA);
    return salvo === "claro" || salvo === "escuro" ? salvo : null;
  } catch {
    return null; // armazenamento bloqueado: segue o sistema
  }
};

const consultaEscuro = () => window.matchMedia("(prefers-color-scheme: dark)");

const aplicar = (tema: Tema) => {
  const raiz = document.documentElement;
  raiz.classList.toggle("dark", tema === "escuro");
  raiz.style.colorScheme = tema === "escuro" ? "dark" : "light";
};

/**
 * Executa a troca de tema com um fade entre o antes e o depois.
 *
 * `startViewTransition` fotografa a tela, deixa `atualizar` mudar o DOM e faz a
 * transição entre as duas imagens (a duração e a curva estão em `App.css`). É
 * preferível a animar cor por cor nos elementos: isso sobrescreveria as
 * `transition-*` que os componentes já têm (largura da barra lateral, hover dos
 * botões) e faria a troca ser mais lenta onde há mais elementos.
 *
 * Sem a API, ou com `prefers-reduced-motion`, a troca é instantânea.
 */
const comTransicao = (atualizar: () => void) => {
  const reduzir = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduzir || typeof document.startViewTransition !== "function") {
    atualizar();
    return;
  }
  document.startViewTransition(atualizar);
};

/**
 * Tema da interface. A classe `dark` no <html> é o que troca os tokens (ver
 * `.dark` em `App.css`). Quem a aplica pela primeira vez é o script do
 * `index.html`, antes da primeira pintura; aqui o estado só parte do que ele
 * deixou, para os dois nunca discordarem.
 *
 * Regra: a escolha do usuário vale e é lembrada; enquanto ele não escolher, a
 * interface acompanha o tema do sistema, inclusive se ele mudar com o app aberto.
 * As duas trocas (clique e mudança do sistema) passam por `mudarPara`, então
 * ambas animam do mesmo jeito.
 */
export function ThemeProvider({ children }: { children: ReactNode }) {
  const [tema, setTema] = useState<Tema>(() =>
    document.documentElement.classList.contains("dark") ? "escuro" : "claro",
  );
  const [modoTema, setModoTema] = useState<ModoTema>(() => lerEscolha() ?? "sistema");

  // Valor mais recente para o `alternar` ler sem depender de closure velha.
  const temaRef = useRef(tema);

  useEffect(() => {
    temaRef.current = tema;
    aplicar(tema);
  }, [tema]);

  const mudarPara = useCallback((novo: Tema) => {
    if (novo === temaRef.current) return;
    // O destino já vale como "tema atual": uma segunda troca que chegue antes de
    // a transição aplicar esta (o sistema indo e voltando) compara com ele. Antes
    // ela comparava com o tema velho, era descartada, e a tela ficava no errado.
    temaRef.current = novo;
    comTransicao(() => {
      // Classe do <html> E estado (o ícone sol/lua) mudam DENTRO da transição:
      // se o React atualizasse depois, a foto "nova" sairia com o ícone velho.
      aplicar(novo);
      flushSync(() => setTema(novo));
    });
  }, []);

  useEffect(() => {
    const consulta = consultaEscuro();
    // Ao imprimir (o laudo em PDF, `files:savePdf`) o Chromium passa a responder
    // "tema claro" e volta ao fim: não é o sistema mudando, e seguir isso trocaria
    // o tema da tela no meio da impressão. Medido: beforeprint → claro →
    // afterprint → escuro.
    let imprimindo = false;
    const aoImprimir = () => (imprimindo = true);
    const aoTerminarImpressao = () => (imprimindo = false);
    const aoMudarSistema = (e: MediaQueryListEvent) => {
      if (!imprimindo && lerEscolha() === null) mudarPara(e.matches ? "escuro" : "claro");
    };
    consulta.addEventListener("change", aoMudarSistema);
    window.addEventListener("beforeprint", aoImprimir);
    window.addEventListener("afterprint", aoTerminarImpressao);
    return () => {
      consulta.removeEventListener("change", aoMudarSistema);
      window.removeEventListener("beforeprint", aoImprimir);
      window.removeEventListener("afterprint", aoTerminarImpressao);
    };
  }, [mudarPara]);

  const definirModoTema = useCallback(
    (modo: ModoTema) => {
      setModoTema(modo);
      try {
        if (modo === "sistema") localStorage.removeItem(CHAVE_TEMA);
        else localStorage.setItem(CHAVE_TEMA, modo);
      } catch {
        // sem armazenamento: vale só nesta sessão
      }
      const alvo: Tema = modo === "sistema" ? (consultaEscuro().matches ? "escuro" : "claro") : modo;
      mudarPara(alvo);
    },
    [mudarPara],
  );

  const alternar = useCallback(() => {
    const novo: Tema = temaRef.current === "escuro" ? "claro" : "escuro";
    definirModoTema(novo);
  }, [definirModoTema]);

  return (
    <ThemeContext.Provider value={{ tema, modoTema, alternar, definirModoTema }}>
      {children}
    </ThemeContext.Provider>
  );
}
