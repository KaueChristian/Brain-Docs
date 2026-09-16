import type { AuditDoc } from "@/types/audit";
import {
  createContext,
  useContext,
  useState,
  type ReactNode,
  type Dispatch,
  type SetStateAction,
} from "react";

type LoadedDocsContextType = {
  loadedDocs?: AuditDoc[];
  setLoadedDocs: Dispatch<SetStateAction<AuditDoc[]>>;
};

export const LoadedDocsContext = createContext<LoadedDocsContextType | undefined>(
  undefined,
);

export function LoadedDocsProvider({ children }: { children: ReactNode }) {
  const [loadedDocs, setLoadedDocs] = useState<AuditDoc[]>([]);

  return (
    <LoadedDocsContext.Provider value={{ loadedDocs, setLoadedDocs }}>
      {children}
    </LoadedDocsContext.Provider>
  );
}

export const useLoadedDocs = () => {
  const context = useContext(LoadedDocsContext);

  if (!context) {
    throw new Error("useLoadedDocs must be used within a LoadedDocsProvider");
  }

  return context;
};
