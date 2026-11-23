import { createContext, useContext } from "react";
import type { PerfilAcesso } from "@/services/apiService";

export const CHAVE_PERFIL_ACESSO = "brain-docs:perfil-acesso";

export const ROTULO_PERFIL: Record<PerfilAcesso, string> = {
  administrador: "Administrador",
  auditor_senior: "Auditor sênior",
  auditor_junior: "Auditor júnior",
  leitor: "Leitor",
};

export const DESCRICAO_PERFIL: Record<PerfilAcesso, string> = {
  administrador: "Acesso integral: público, interno, confidencial e restrito.",
  auditor_senior: "Acessa documentos públicos, internos e confidenciais.",
  auditor_junior: "Acessa documentos públicos e de uso interno.",
  leitor: "Somente documentos públicos (normas, editais, leis).",
};

export const PERFIS_ORDENADOS: PerfilAcesso[] = [
  "administrador",
  "auditor_senior",
  "auditor_junior",
  "leitor",
];

export const PerfilAcessoContext = createContext<
  { perfil: PerfilAcesso; definirPerfil: (perfil: PerfilAcesso) => void } | undefined
>(undefined);

export const usePerfilAcesso = () => {
  const ctx = useContext(PerfilAcessoContext);
  if (!ctx) throw new Error("usePerfilAcesso must be used within a PerfilAcessoProvider");
  return ctx;
};
