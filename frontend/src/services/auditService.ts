import type { Audit, AuditMessage, AuditMeta } from "@/types/audit";
import { fileService } from "./fileService";
import { dirService } from "./dirService";

export const auditService = {
  /** Nome do usuário local, gravado em `general.json` na primeira execução. */
  async getUsername(): Promise<string | undefined> {
    const general = JSON.parse(
      await fileService.read(await dirService.generalDataPath()),
    );
    return typeof general.username === "string" ? general.username : undefined;
  },

  async getAllResumed(): Promise<AuditMeta[]> {
    const general = JSON.parse(
      await fileService.read(await dirService.generalDataPath()),
    );

    return Promise.all(
      general.audits.map(async (id: string) => {
        const data = JSON.parse(await fileService.read(await dirService.auditMetaPath(id)))
        return {
          date: new Date(data.date),
          docs: data.docs,
          id: data.id,
          name: data.name
        } as AuditMeta
      }),
    );
  },

  async getAudit(auditId: string): Promise<Audit> {
    const metaPath = await dirService.auditMetaPath(auditId);
    const docsPath = await dirService.auditDocsPath(auditId);
    const contPath = await dirService.auditContPath(auditId);

    let meta = JSON.parse(await fileService.read(metaPath));
    meta = {...meta, date: new Date(meta.date)};

    return {
      meta: meta,
      docs: JSON.parse(await fileService.read(docsPath)),
      contents: JSON.parse(await fileService.read(contPath))
    }
  },

  async logContent(auditId: string, msg: AuditMessage): Promise<void> {
    const contPath = await dirService.auditContPath(auditId);
    
    let content = JSON.parse(await fileService.read(contPath));
    content.push(msg);

    await fileService.write(contPath, JSON.stringify(content));
  }
};