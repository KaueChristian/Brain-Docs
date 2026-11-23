import { usePreferencias } from "@/context/preferenciasContext";

/** Nome do auditor ativo (assinatura nas mensagens, rodapé e laudos), reativo ao Perfil. */
export const useUsuario = (): string => {
  const { perfilAuditor } = usePreferencias();
  return perfilAuditor.nome;
};
