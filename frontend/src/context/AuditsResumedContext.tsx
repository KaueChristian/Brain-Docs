
import { auditService } from "@/services/auditService";
import { type AuditMeta } from "@/types/audit";
import {
  createContext,
  useContext,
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

  auditService.getAllResumed().then(metas => {setAuditsResumed(metas)});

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
