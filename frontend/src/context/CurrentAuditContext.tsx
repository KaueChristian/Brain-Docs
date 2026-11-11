import { type Audit } from "@/types/audit";
import {
  createContext,
  useContext,
  useState,
  type ReactNode,
  type Dispatch,
  type SetStateAction,
} from "react";

type CurrentAuditContextType = {
  currentAudit?: Audit;
  setCurrentAudit: Dispatch<SetStateAction<Audit | undefined>>;
};

export const CurrentAuditContext = createContext<
  CurrentAuditContextType | undefined
>(undefined);

export function CurrentAuditProvider({ children }: { children: ReactNode }) {
  const [currentAudit, setCurrentAudit] = useState<Audit>();

  return (
    <CurrentAuditContext.Provider value={{ currentAudit, setCurrentAudit }}>
      {children}
    </CurrentAuditContext.Provider>
  );
}

export const useCurrentAudit = () => {
  const context = useContext(CurrentAuditContext);

  if (!context) {
    throw new Error(
      "useCurrentAudit must be used within a CurrentAuditProvider",
    );
  }

  return context;
};
