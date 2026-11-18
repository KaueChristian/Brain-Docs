import { dirService } from "@/services/dirService";
import { fileService } from "@/services/fileService";
import type { Audit, AuditMeta } from "@/types/audit";

export const createNewAudit = async (auditName: string) => {
  const newAuditId = crypto.randomUUID();

  const newAuditMeta: AuditMeta = {
    date: new Date(),
    docs: 0,
    id: newAuditId,
    name: auditName,
    // Nenhuma conversa ainda: a primeira é criada com a primeira pergunta.
    conversas: [],
  };

  const newAudit: Audit = {
    meta: newAuditMeta,
    contents: [],
    docs: []
  }

  const newAuditDirPath = await dirService.auditDir(newAuditId);

  const newAuditMetaPath = await dirService.auditMetaPath(newAuditId);
  const newAuditDocsPath = await dirService.auditDocsPath(newAuditId);
  const conversasIndicePath = await dirService.conversasIndicePath(newAuditId);

  const newAuditDocsDirPath = await dirService.auditDocsDir(newAuditId);

  await dirService.mkdir(newAuditDirPath);

  await fileService.write(
    newAuditMetaPath,
    JSON.stringify({ ...newAuditMeta, conversas: undefined }, null, 2),
  );

  await fileService.write(newAuditDocsPath, JSON.stringify([], null, 2));
  await fileService.write(conversasIndicePath, "[]");
  await dirService.mkdir(await dirService.conversasDir(newAuditId));
  await dirService.mkdir(newAuditDocsDirPath);

  const generalDataPath = await dirService.generalDataPath();

  const general = JSON.parse(await fileService.read(generalDataPath));
  general.audits.push(newAuditId);
  await fileService.write(generalDataPath, JSON.stringify(general))

  return newAudit;
};
