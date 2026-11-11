import { createContext, useContext } from "react";
import type { Marcacao } from "@/features/visualizador/marcacoes";

/** O que o leitor de documentos está mostrando (Etapa 4). */
export interface EstadoVisualizador {
  /** Documento aberto, pelo nome com que está no acervo. */
  arquivo: string;
  /** Página a mostrar quando não há marcação em foco (aberto pela lista de documentos). */
  pagina?: number;
  /** As marcações do parecer em foco, de todos os arquivos que ele cita. */
  marcacoes: Marcacao[];
  /** A marcação em foco: é para ela que o leitor rola, e é dela a nota sobre a página. */
  ativa?: string;
  /** Muda a cada pedido de abertura — inclusive repetido: o leitor volta a rolar até lá. */
  pedido: number;
  /** A conversa deve trazer a citação em foco para a vista (o pedido não veio dela). */
  rolarConversa: boolean;
}

export interface Visualizador {
  /** `undefined`: o leitor está fechado. */
  estado?: EstadoVisualizador;
  /** Abre um documento sem trecho em foco. `marcacoes`: as do parecer que o consultou, se houver. */
  abrirDocumento: (arquivo: string, opcoes?: { pagina?: number; marcacoes?: Marcacao[] }) => void;
  /** Abre o documento de uma marcação, na página dela, com o trecho destacado. */
  abrirMarcacao: (marcacoes: Marcacao[], id: string, opcoes?: { rolarConversa?: boolean }) => void;
  /** Troca a marcação em foco dentro do parecer que já está aberto. */
  selecionarMarcacao: (id: string) => void;
  fechar: () => void;
  /** O documento saiu do acervo: fecha o leitor se era ele, e esquece as marcações dele. */
  esquecerDocumento: (arquivo: string) => void;
}

export const VisualizadorContext = createContext<Visualizador | undefined>(undefined);

export const useVisualizador = () => {
  const context = useContext(VisualizadorContext);
  if (!context) throw new Error("useVisualizador must be used within a VisualizadorProvider");
  return context;
};
