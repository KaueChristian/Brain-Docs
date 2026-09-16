import type { AuditDoc } from "@/types/audit";
import {
  createContext,
  useContext,
  useState,
  type ReactNode,
  type Dispatch,
  type SetStateAction,
} from "react";

type OpenDocContextType = {
  openDoc?: AuditDoc;
  setOpenDoc: Dispatch<SetStateAction<AuditDoc | undefined>>;
};

export const OpenDocContext = createContext<OpenDocContextType | undefined>(
  undefined,
);

export function OpenDocsProvider({ children }: { children: ReactNode }) {
  const [openDoc, setOpenDoc] = useState<AuditDoc>();

  return (
    <OpenDocContext.Provider value={{ openDoc, setOpenDoc }}>
      {children}
    </OpenDocContext.Provider>
  );
}

export const useOpenDoc = () => {
  const context = useContext(OpenDocContext);

  if (!context) {
    throw new Error("useOpenDoc must be used within a OpenDocProvider");
  }

  return context;
};
