import { useCallback, useState, type ReactNode } from "react";
import type { PerfilAcesso } from "@/services/apiService";
import { CHAVE_PERFIL_ACESSO, PERFIS_ORDENADOS, PerfilAcessoContext } from "./perfilAcessoContext";

const lerInicial = (): PerfilAcesso => {
  try {
    const salvo = localStorage.getItem(CHAVE_PERFIL_ACESSO);
    if (salvo && PERFIS_ORDENADOS.includes(salvo as PerfilAcesso)) {
      return salvo as PerfilAcesso;
    }
  } catch {
    /* sem localStorage */
  }
  return "administrador";
};

export const PerfilAcessoProvider = ({ children }: { children: ReactNode }) => {
  const [perfil, setPerfil] = useState<PerfilAcesso>(lerInicial);

  const definirPerfil = useCallback((novo: PerfilAcesso) => {
    setPerfil(novo);
    try {
      localStorage.setItem(CHAVE_PERFIL_ACESSO, novo);
    } catch {
      /* sem localStorage */
    }
  }, []);

  return (
    <PerfilAcessoContext.Provider value={{ perfil, definirPerfil }}>
      {children}
    </PerfilAcessoContext.Provider>
  );
};
