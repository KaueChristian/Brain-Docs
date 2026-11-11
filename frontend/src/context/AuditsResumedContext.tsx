import { auditService } from "@/services/auditService";
import { type AuditMeta } from "@/types/audit";
import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
  type Dispatch,
  type SetStateAction,
} from "react";

type AuditsResumedContextType = {
  auditsResumed: AuditMeta[];
  setAuditsResumed: Dispatch<SetStateAction<AuditMeta[]>>;
};

export const AuditsResumedContext = createContext<
  AuditsResumedContextType | undefined
>(undefined);

export function AuditsResumedProvider({ children }: { children: ReactNode }) {
  const [auditsResumed, setAuditsResumed] = useState<AuditMeta[]>([]);

  // Uma leitura ao abrir. Chamada direto no corpo do componente, cada
  // resposta disparava um novo render, que disparava uma nova leitura via IPC
  // — um laço infinito de leitura de disco enquanto o app estivesse aberto.
  useEffect(() => {
    auditService.getAllResumed().then(setAuditsResumed);
  }, []);

  return (
    <AuditsResumedContext.Provider value={{ auditsResumed, setAuditsResumed }}>
      {children}
    </AuditsResumedContext.Provider>
  );
}

export const useAuditsResumed = () => {
  const context = useContext(AuditsResumedContext);

  if (!context) {
    throw new Error(
      "useAuditsResumed must be used within a AuditsResumedProvider",
    );
  }

  return context;
};
