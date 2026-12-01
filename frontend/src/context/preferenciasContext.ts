import { createContext, useContext } from "react";
import type { AreaAtuacaoId } from "@/services/apiService";

export interface PerfilAuditor {
  nome: string;
  cargo: string;
  registro: string;
  organizacao: string;
  areaAtuacao: AreaAtuacaoId;
  focoProfissional: string;
}

export interface PreferenciasInterface {
  /** Etapa 4: abre o leitor de PDF automaticamente quando o parecer final chega. */
  abrirLeitorAutomatico: boolean;
  /** Diferencial #2: data fixa (AAAA-MM-DD) enviada em `data_referencia` nas consultas; "" = hoje / data da pergunta. */
  dataReferenciaPadrao: string;
}

export const PERFIL_AUDITOR_PADRAO: PerfilAuditor = {
  nome: "Inspector_401",
  cargo: "",
  registro: "",
  organizacao: "",
  areaAtuacao: "geral",
  focoProfissional: "",
};

export const PREFERENCIAS_PADRAO: PreferenciasInterface = {
  abrirLeitorAutomatico: true,
  dataReferenciaPadrao: "",
};

export const CHAVE_PREFERENCIAS = "brain-docs:preferencias";
export const CHAVE_PERFIL_FALLBACK = "brain-docs:perfil-auditor";

export const AREAS_CATALOGO: {
  id: AreaAtuacaoId;
  rotulo: string;
  resumo: string;
  subtitulo: string;
  sugestoes: { rotulo: string; pergunta: string }[];
}[] = [
  {
    id: "geral",
    rotulo: "Auditoria Geral",
    resumo: "Modo padrão do Brain-Docs, sem especialização adicional de domínio.",
    subtitulo:
      "Pergunte sobre contratos, editais e normas do acervo. Cada parecer indica o arquivo e a página de onde saiu, para você conferir na fonte.",
    sugestoes: [
      {
        rotulo: "prazos e vigência",
        pergunta: "Qual é o prazo de vigência do contrato e em que condições ele pode ser prorrogado?",
      },
      {
        rotulo: "obrigações",
        pergunta: "Quais são as obrigações da contratada previstas no contrato?",
      },
      {
        rotulo: "normas citadas",
        pergunta: "Quais normas o edital cita, e todas elas constam no acervo?",
      },
      {
        rotulo: "penalidades",
        pergunta: "Quais penalidades estão previstas para o descumprimento do contrato?",
      },
    ],
  },
  {
    id: "contabil_financeira",
    rotulo: "Auditoria Contábil & Financeira",
    resumo: "Demonstrações contábeis, materialidade, conciliações, NBC TA 200/240/500 e controles internos.",
    subtitulo:
      "Foco em evidência contábil, conciliação financeira e conformidade com as NBC TA. Cada achado aponta exatamente o dispositivo ou linha auditada.",
    sugestoes: [
      {
        rotulo: "reconciliação",
        pergunta: "Os pagamentos registrados na planilha respeitam o valor global, o número de parcelas e a vigência do contrato?",
      },
      {
        rotulo: "conformidade NBC",
        pergunta: "O relatório de auditoria atende a todas as exigências previstas no documento-modelo de referência?",
      },
      {
        rotulo: "cláusulas financeiras",
        pergunta: "Liste todas as cláusulas sobre pagamento, reajuste e garantia previstas nos documentos.",
      },
      {
        rotulo: "vigência normativa",
        pergunta: "As resoluções e normas contábeis citadas nos documentos estão vigentes na data analisada?",
      },
    ],
  },
  {
    id: "licitacoes_contratos",
    rotulo: "Licitações & Contratos Públicos",
    resumo: "Lei nº 14.133/2021, editais, habilitação, fiscalização contratual, aditivos e sanções.",
    subtitulo:
      "Foco em editais, contratos administrativos, fiscalização e sanções sob a Lei nº 14.133/2021, com rastreabilidade visual de cada cláusula.",
    sugestoes: [
      {
        rotulo: "fiscalização",
        pergunta: "Liste todas as cláusulas e artigos sobre fiscalização previstos no edital e no contrato.",
      },
      {
        rotulo: "sanções e multas",
        pergunta: "Quais sanções administrativas e percentuais de multa estão previstos para descumprimento?",
      },
      {
        rotulo: "habilitação",
        pergunta: "Quais documentos e atestados de qualificação técnica o edital exige para habilitação?",
      },
      {
        rotulo: "reconciliação de medições",
        pergunta: "Os pagamentos da planilha estão dentro do limite global e do prazo de vigência contratual?",
      },
    ],
  },
  {
    id: "compliance_lgpd",
    rotulo: "Compliance & LGPD",
    resumo: "Lei nº 13.709/2018 (LGPD), governança de dados pessoais, sigilo e gestão de riscos.",
    subtitulo:
      "Foco em conformidade regulatória, sigilo, tratamento de dados pessoais e lacunas de controle, operando 100% localmente.",
    sugestoes: [
      {
        rotulo: "sigilo e dados",
        pergunta: "Liste todas as cláusulas sobre sigilo, confidencialidade ou proteção de dados presentes no acervo.",
      },
      {
        rotulo: "lacunas de conformidade",
        pergunta: "O documento examinado atende a todas as exigências de conformidade definidas na referência?",
      },
      {
        rotulo: "normas sem lastro",
        pergunta: "Quais leis ou resoluções citadas nos documentos não constam no acervo desta auditoria?",
      },
      {
        rotulo: "penalidades",
        pergunta: "Quais responsabilidades e penalidades estão previstas em caso de violação de sigilo ou descumprimento?",
      },
    ],
  },
  {
    id: "juridico_regulatorio",
    rotulo: "Jurídico & Regulatório",
    resumo: "Hierarquia normativa, vigência e revogação, obrigações contratuais e cláusulas de risco.",
    subtitulo:
      "Foco em interpretação literal de dispositivos, vigência/revogação de normas e comparação estrutural entre instrumentos jurídicos.",
    sugestoes: [
      {
        rotulo: "revogação e vigência",
        pergunta: "As resoluções e normas do acervo estão em vigor ou foram revogadas por norma posterior?",
      },
      {
        rotulo: "comparação de minuta",
        pergunta: "Compare as seções do documento examinado contra o documento-modelo de referência e aponte divergências.",
      },
      {
        rotulo: "rescisão e garantia",
        pergunta: "Quais hipóteses de rescisão antecipada e exigências de garantia constam nos contratos?",
      },
      {
        rotulo: "remissões normativas",
        pergunta: "Liste todas as ocorrências de leis, decretos ou resoluções citados no acervo.",
      },
    ],
  },
  {
    id: "controladoria_interna",
    rotulo: "Controladoria & Auditoria Interna",
    resumo: "Conformidade operacional, segregação de funções, políticas internas e recomendações.",
    subtitulo:
      "Foco em controles internos, segregação de funções, aderência a políticas e conferência integral de obrigações e pagamentos.",
    sugestoes: [
      {
        rotulo: "pagamentos × regra",
        pergunta: "Verifique todas as linhas da planilha de pagamentos contra os limites e prazos do contrato.",
      },
      {
        rotulo: "obrigações internas",
        pergunta: "O relatório examinado evidencia todas as exigências estabelecidas na norma ou modelo de referência?",
      },
      {
        rotulo: "varredura de controles",
        pergunta: "Liste todas as cláusulas e dispositivos relacionados a controle, aprovação ou fiscalização.",
      },
      {
        rotulo: "estrutura do relatório",
        pergunta: "Compare a estrutura do relatório examinado com o modelo padrão e indique seções ausentes.",
      },
    ],
  },
];

export const obterInfoArea = (id: AreaAtuacaoId) =>
  AREAS_CATALOGO.find((a) => a.id === id) ?? AREAS_CATALOGO[0];

/** Assinatura completa do auditor para o cabeçalho do laudo em PDF (`PapelLaudo.tsx`). */
export const formatarResponsavelLaudo = (p: PerfilAuditor): string => {
  const partes = [p.nome.trim() || PERFIL_AUDITOR_PADRAO.nome];
  if (p.cargo.trim()) partes.push(p.cargo.trim());
  if (p.registro.trim()) partes.push(p.registro.trim());
  if (p.organizacao.trim()) partes.push(p.organizacao.trim());
  return partes.join(" · ");
};

export interface PreferenciasContextValue {
  perfilAuditor: PerfilAuditor;
  preferencias: PreferenciasInterface;
  salvarPerfilAuditor: (proximo: PerfilAuditor) => Promise<{ backendSincronizado: boolean; aviso?: string }>;
  atualizarPreferencias: (patch: Partial<PreferenciasInterface>) => void;
  restaurarPreferenciasLocais: () => void;
}

export const PreferenciasContext = createContext<PreferenciasContextValue | undefined>(undefined);

export const usePreferencias = (): PreferenciasContextValue => {
  const ctx = useContext(PreferenciasContext);
  if (!ctx) throw new Error("usePreferencias must be used within a PreferenciasProvider");
  return ctx;
};
