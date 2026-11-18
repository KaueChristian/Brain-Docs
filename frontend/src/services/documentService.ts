import type { AuditDoc, AuditMessage, AuditMeta } from "@/types/audit";
import { marcarFonteRemovida } from "@/features/home/historico";
import { dirService } from "./dirService";
import { fileService } from "./fileService";

/** O que mudou numa auditoria quando um documento deixou de existir. */
export interface AuditoriaAfetada {
  auditId: string;
  /** Quantos documentos a auditoria passou a listar. */
  docs: number;
}

/**
 * Tira `nome` das listas de documentos de TODAS as auditorias e marca os
 * pareceres que se apoiaram nele.
 *
 * O acervo indexado é um só (a busca consulta tudo, e o índice é por nome de
 * arquivo), então remover o documento apaga o índice dele para todas as
 * auditorias. Deixar o nome na lista de outra auditoria mostraria um documento
 * que a busca já não tem.
 *
 * Falhas em uma auditoria não impedem as demais: o documento já saiu do acervo,
 * e uma lista local desatualizada é pior se ficar pela metade.
 */
export const esquecerDocumentoNasAuditorias = async (nome: string): Promise<AuditoriaAfetada[]> => {
  const general = JSON.parse(await fileService.read(await dirService.generalDataPath()));
  const afetadas: AuditoriaAfetada[] = [];

  for (const auditId of general.audits as string[]) {
    try {
      const docsPath = await dirService.auditDocsPath(auditId);
      const docs: AuditDoc[] = JSON.parse(await fileService.read(docsPath));
      const restantes = docs.filter((d) => d.name !== nome);

      if (restantes.length !== docs.length) {
        await fileService.write(docsPath, JSON.stringify(restantes));

        const metaPath = await dirService.auditMetaPath(auditId);
        const meta: AuditMeta = JSON.parse(await fileService.read(metaPath));
        meta.docs = restantes.length;
        await fileService.write(metaPath, JSON.stringify(meta));

        afetadas.push({ auditId, docs: restantes.length });
      }

      // Os pareceres de TODAS as conversas da auditoria: o acervo é comum a elas.
      const conversas: { id: string }[] = JSON.parse(
        await fileService.read(await dirService.conversasIndicePath(auditId)),
      );
      for (const { id } of conversas) {
        const contPath = await dirService.conversaPath(auditId, id);
        const conteudo: AuditMessage[] = JSON.parse(await fileService.read(contPath));
        const marcado = marcarFonteRemovida(conteudo, nome);
        if (marcado !== conteudo) await fileService.write(contPath, JSON.stringify(marcado));
      }
    } catch (err) {
      console.error(`Não foi possível atualizar a auditoria ${auditId} após remover ${nome}:`, err);
    }
  }

  return afetadas;
};
