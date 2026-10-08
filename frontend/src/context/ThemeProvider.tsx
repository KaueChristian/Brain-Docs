import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { CHAVE_TEMA, ThemeContext, type Tema } from "./themeContext";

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

  // Valor mais recente para o `alternar` ler sem depender de closure velha.
  const temaRef = useRef(tema);

  useEffect(() => {
    temaRef.current = tema;
    aplicar(tema);
  }, [tema]);

  const mudarPara = useCallback((novo: Tema) => {
    if (novo === temaRef.current) return;
    comTransicao(() => {
      // Classe do <html> E estado (o ícone sol/lua) mudam DENTRO da transição:
      // se o React atualizasse depois, a foto "nova" sairia com o ícone velho.
      aplicar(novo);
      flushSync(() => setTema(novo));
    });
  }, []);

  useEffect(() => {
    const consulta = consultaEscuro();
    const aoMudarSistema = (e: MediaQueryListEvent) => {
      if (lerEscolha() === null) mudarPara(e.matches ? "escuro" : "claro");
    };
    consulta.addEventListener("change", aoMudarSistema);
    return () => consulta.removeEventListener("change", aoMudarSistema);
  }, [mudarPara]);

  const alternar = useCallback(() => {
    const novo: Tema = temaRef.current === "escuro" ? "claro" : "escuro";
    try {
      localStorage.setItem(CHAVE_TEMA, novo);
    } catch {
      // sem armazenamento: vale só nesta sessão
    }
    mudarPara(novo);
  }, [mudarPara]);

  return <ThemeContext.Provider value={{ tema, alternar }}>{children}</ThemeContext.Provider>;
}
