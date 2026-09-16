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
  };

  const newAudit: Audit = {
    meta: newAuditMeta,
    contents: [],
    docs: []
  }

  const newAuditDirPath = await dirService.auditDir(newAuditId);

  const newAuditMetaPath = await dirService.auditMetaPath(newAuditId);
  const newAuditDocsPath = await dirService.auditDocsPath(newAuditId);
  const newAuditContPath = await dirService.auditContPath(newAuditId);

  const newAuditDocsDirPath = await dirService.auditDocsDir(newAuditId);

  await dirService.mkdir(newAuditDirPath);

  await fileService.write(
    newAuditMetaPath,
    JSON.stringify(newAuditMeta, null, 2),
  );

  await fileService.write(newAuditDocsPath, JSON.stringify([], null, 2));
  await fileService.write(newAuditContPath, JSON.stringify([], null, 2));
  await dirService.mkdir(newAuditDocsDirPath);

  const generalDataPath = await dirService.generalDataPath();

  const general = JSON.parse(await fileService.read(generalDataPath));
  general.audits.push(newAuditId);
  await fileService.write(generalDataPath, JSON.stringify(general))

  return newAudit;
};
