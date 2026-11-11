import { createContext, useContext } from "react";

export type Tema = "claro" | "escuro";

/** Onde a escolha do usuário fica; o script do `index.html` lê a mesma chave. */
export const CHAVE_TEMA = "brain-docs:tema";

export const ThemeContext = createContext<
  { tema: Tema; alternar: () => void } | undefined
>(undefined);

export const useTema = () => {
  const context = useContext(ThemeContext);
  if (!context) throw new Error("useTema must be used within a ThemeProvider");
  return context;
};
