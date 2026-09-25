import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

type SidebarContextType = {
  aberta: boolean;
  alternar: () => void;
};

const CHAVE = "brain-docs:sidebar-aberta";

const lerPreferencia = () => {
  try {
    return localStorage.getItem(CHAVE) !== "0";
  } catch {
    return true;
  }
};

export const SidebarContext = createContext<SidebarContextType | undefined>(
  undefined,
);

/** Barra lateral recolhível (Ctrl+B), lembrada entre sessões. */
export function SidebarProvider({ children }: { children: ReactNode }) {
  const [aberta, setAberta] = useState(lerPreferencia);

  const alternar = useCallback(() => setAberta((a) => !a), []);

  useEffect(() => {
    try {
      localStorage.setItem(CHAVE, aberta ? "1" : "0");
    } catch {
      // Preferência de conveniência: sem armazenamento, só não é lembrada.
    }
  }, [aberta]);

  useEffect(() => {
    const aoTeclar = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") {
        e.preventDefault();
        alternar();
      }
    };
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
  }, [alternar]);

  return (
    <SidebarContext.Provider value={{ aberta, alternar }}>
      {children}
    </SidebarContext.Provider>
  );
}

export const useSidebar = () => {
  const context = useContext(SidebarContext);

  if (!context) {
    throw new Error("useSidebar must be used within a SidebarProvider");
  }

  return context;
};
