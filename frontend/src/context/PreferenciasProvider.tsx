import { useCallback, useEffect, useState, type ReactNode } from "react";
import { apiService, type AreaAtuacaoId } from "@/services/apiService";
import { auditService } from "@/services/auditService";
import {
  AREAS_CATALOGO,
  CHAVE_PERFIL_FALLBACK,
  CHAVE_PREFERENCIAS,
  PERFIL_AUDITOR_PADRAO,
  PREFERENCIAS_PADRAO,
  PreferenciasContext,
  type PerfilAuditor,
  type PreferenciasInterface,
} from "./preferenciasContext";

const AREA_VALIDA = new Set<string>(AREAS_CATALOGO.map((a) => a.id));

const normalizarArea = (raw: unknown): AreaAtuacaoId =>
  typeof raw === "string" && AREA_VALIDA.has(raw) ? (raw as AreaAtuacaoId) : "geral";

const lerPreferencias = (): PreferenciasInterface => {
  try {
    const salvo = JSON.parse(localStorage.getItem(CHAVE_PREFERENCIAS) ?? "{}");
    return {
      abrirLeitorAutomatico:
        typeof salvo.abrirLeitorAutomatico === "boolean"
          ? salvo.abrirLeitorAutomatico
          : PREFERENCIAS_PADRAO.abrirLeitorAutomatico,
      dataReferenciaPadrao:
        typeof salvo.dataReferenciaPadrao === "string" && /^\d{4}-\d{2}-\d{2}$/.test(salvo.dataReferenciaPadrao)
          ? salvo.dataReferenciaPadrao
          : "",
    };
  } catch {
    return PREFERENCIAS_PADRAO;
  }
};

const lerPerfilFallback = (): PerfilAuditor => {
  try {
    const salvo = JSON.parse(localStorage.getItem(CHAVE_PERFIL_FALLBACK) ?? "{}");
    return {
      nome: typeof salvo.nome === "string" && salvo.nome.trim() ? salvo.nome.trim() : PERFIL_AUDITOR_PADRAO.nome,
      cargo: typeof salvo.cargo === "string" ? salvo.cargo : "",
      registro: typeof salvo.registro === "string" ? salvo.registro : "",
      organizacao: typeof salvo.organizacao === "string" ? salvo.organizacao : "",
      areaAtuacao: normalizarArea(salvo.areaAtuacao),
      focoProfissional: typeof salvo.focoProfissional === "string" ? salvo.focoProfissional : "",
    };
  } catch {
    return PERFIL_AUDITOR_PADRAO;
  }
};

export function PreferenciasProvider({ children }: { children: ReactNode }) {
  const [perfilAuditor, setPerfilAuditor] = useState<PerfilAuditor>(lerPerfilFallback);
  const [preferencias, setPreferencias] = useState<PreferenciasInterface>(lerPreferencias);

  useEffect(() => {
    let ativo = true;
    auditService
      .getPerfil()
      .then((lido) => {
        if (!ativo || !lido) return;
        setPerfilAuditor({
          nome: lido.nome || PERFIL_AUDITOR_PADRAO.nome,
          cargo: lido.cargo ?? "",
          registro: lido.registro ?? "",
          organizacao: lido.organizacao ?? "",
          areaAtuacao: normalizarArea(lido.areaAtuacao),
          focoProfissional: lido.focoProfissional ?? "",
        });
      })
      .catch(() => {
        /* fora do Electron ou antes da inicialização: mantém fallback local */
      });
    return () => {
      ativo = false;
    };
  }, []);

  const salvarPerfilAuditor = useCallback(async (proximo: PerfilAuditor) => {
    const normalizado: PerfilAuditor = {
      nome: proximo.nome.trim() || PERFIL_AUDITOR_PADRAO.nome,
      cargo: proximo.cargo.trim(),
      registro: proximo.registro.trim(),
      organizacao: proximo.organizacao.trim(),
      areaAtuacao: normalizarArea(proximo.areaAtuacao),
      focoProfissional: proximo.focoProfissional.trim().slice(0, 200),
    };

    setPerfilAuditor(normalizado);
    try {
      localStorage.setItem(CHAVE_PERFIL_FALLBACK, JSON.stringify(normalizado));
    } catch {
      /* ignore */
    }

    try {
      await auditService.salvarPerfil(normalizado);
    } catch {
      /* fora do Electron ou disco indisponível: já salvo em localStorage */
    }

    // Sincroniza a área de atuação e o foco profissional com o backend para
    // influenciar de fato o prompt do auditor.
    try {
      await apiService.atualizarConfiguracoes({
        area_atuacao: normalizado.areaAtuacao,
        foco_profissional: normalizado.focoProfissional,
      });
      return { backendSincronizado: true };
    } catch (e) {
      return {
        backendSincronizado: false,
        aviso: `Perfil salvo localmente, mas o backend não respondeu para sincronizar a área de atuação (${(e as Error).message}).`,
      };
    }
  }, []);

  const atualizarPreferencias = useCallback((patch: Partial<PreferenciasInterface>) => {
    setPreferencias((atual) => {
      const proximo: PreferenciasInterface = {
        abrirLeitorAutomatico:
          typeof patch.abrirLeitorAutomatico === "boolean"
            ? patch.abrirLeitorAutomatico
            : atual.abrirLeitorAutomatico,
        dataReferenciaPadrao:
          patch.dataReferenciaPadrao !== undefined
            ? /^\d{4}-\d{2}-\d{2}$/.test(patch.dataReferenciaPadrao)
              ? patch.dataReferenciaPadrao
              : ""
            : atual.dataReferenciaPadrao,
      };
      try {
        localStorage.setItem(CHAVE_PREFERENCIAS, JSON.stringify(proximo));
      } catch {
        /* ignore */
      }
      return proximo;
    });
  }, []);

  const restaurarPreferenciasLocais = useCallback(() => {
    setPreferencias(PREFERENCIAS_PADRAO);
    try {
      localStorage.removeItem(CHAVE_PREFERENCIAS);
    } catch {
      /* ignore */
    }
  }, []);

  return (
    <PreferenciasContext.Provider
      value={{
        perfilAuditor,
        preferencias,
        salvarPerfilAuditor,
        atualizarPreferencias,
        restaurarPreferenciasLocais,
      }}
    >
      {children}
    </PreferenciasContext.Provider>
  );
}
