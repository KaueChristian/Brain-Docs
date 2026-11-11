import { randomUUID } from "crypto";
import fs from "fs/promises";
import path from "path";
import { tituloDaConversa } from "../src/utils/tituloDaConversa";

/*
 * Uma auditoria é uma pasta de conversas que compartilham o mesmo acervo.
 *
 *   <auditoria>/meta.json        nome, data, contagem de documentos
 *   <auditoria>/docs.json        o acervo (REC-9) — comum a todas as conversas
 *   <auditoria>/conversas.json   índice: id, título, criada, atualizada
 *   <auditoria>/conversas/<id>.json   as mensagens de cada conversa
 *
 * Até 11/11/2026 cada auditoria tinha uma conversa só, em `cont.json`.
 */

/** Ids de auditoria e de conversa viram nome de arquivo: só UUID-like. */
const ID_VALIDO = /^[A-Za-z0-9-]{1,64}$/;

export const validarId = (id: string, oque: string) => {
  if (!ID_VALIDO.test(id)) throw new Error(`${oque} inválido: ${JSON.stringify(id)}`);
  return id;
};

export interface ConversaIndice {
  id: string;
  titulo: string;
  criada: string;
  atualizada: string;
}

const existe = async (p: string) => {
  try {
    await fs.access(p);
    return true;
  } catch {
    return false;
  }
};

/**
 * Converte a auditoria do formato antigo (uma conversa em `cont.json`) para o
 * de pastas. Idempotente: a presença de `conversas.json` diz que já foi feito.
 *
 * Nada é apagado: o `cont.json` é renomeado para `cont.migrado.json` só depois
 * que a conversa nova e o índice estão gravados. Uma conversa vazia não vira
 * conversa (é o que uma auditoria recém-criada tinha).
 */
export const migrarAuditoria = async (dir: string): Promise<"migrada" | "ja_migrada" | "sem_auditoria"> => {
  const indicePath = path.join(dir, "conversas.json");
  if (await existe(indicePath)) return "ja_migrada";

  const metaPath = path.join(dir, "meta.json");
  if (!(await existe(metaPath))) return "sem_auditoria";

  const meta = JSON.parse(await fs.readFile(metaPath, "utf-8"));
  const contPath = path.join(dir, "cont.json");
  const mensagens: { role: string; content: string }[] = (await existe(contPath))
    ? JSON.parse(await fs.readFile(contPath, "utf-8"))
    : [];

  await fs.mkdir(path.join(dir, "conversas"), { recursive: true });

  const indice: ConversaIndice[] = [];
  if (mensagens.length > 0) {
    const id = randomUUID();
    const quando = typeof meta.date === "string" ? meta.date : new Date().toISOString();
    await fs.writeFile(path.join(dir, "conversas", `${id}.json`), JSON.stringify(mensagens), "utf-8");
    indice.push({ id, titulo: tituloDaConversa(mensagens), criada: quando, atualizada: quando });
  }

  await fs.writeFile(indicePath, JSON.stringify(indice), "utf-8");
  if (await existe(contPath)) await fs.rename(contPath, path.join(dir, "cont.migrado.json"));
  return "migrada";
};

/** Migra todas as auditorias listadas em `general.json`. Uma falha não impede as demais. */
export const migrarAuditorias = async (auditsDir: string) => {
  const generalPath = path.join(auditsDir, "general.json");
  if (!(await existe(generalPath))) return;

  const general = JSON.parse(await fs.readFile(generalPath, "utf-8"));
  for (const id of (general.audits ?? []) as string[]) {
    try {
      const resultado = await migrarAuditoria(path.join(auditsDir, validarId(id, "Auditoria")));
      if (resultado === "migrada") console.log(`[conversas] auditoria ${id} migrada para pastas de conversas`);
    } catch (err) {
      console.error(`[conversas] não foi possível migrar a auditoria ${id}:`, err);
    }
  }
};
