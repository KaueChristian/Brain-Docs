import type { Audit, AuditDoc, AuditMessage, AuditMeta, ConversaMeta } from "@/types/audit";
import type { PapelDoDocumento } from "./apiService";
import { tituloDaConversa } from "@/utils/tituloDaConversa";
import { fileService } from "./fileService";
import { dirService } from "./dirService";

/** Como `conversas.json` guarda cada conversa (datas em ISO). */
interface ConversaGravada {
  id: string;
  titulo: string;
  criada: string;
  atualizada: string;
}

const lerConversa = (c: ConversaGravada): ConversaMeta => ({
  id: c.id,
  titulo: c.titulo,
  criada: new Date(c.criada),
  atualizada: new Date(c.atualizada),
});

const gravarConversa = (c: ConversaMeta): ConversaGravada => ({
  id: c.id,
  titulo: c.titulo,
  criada: c.criada.toISOString(),
  atualizada: c.atualizada.toISOString(),
});

/** Mais recente primeiro. */
export const ordenarConversas = (conversas: ConversaMeta[]) =>
  [...conversas].sort((a, b) => b.atualizada.getTime() - a.atualizada.getTime());

const lerIndice = async (auditId: string): Promise<ConversaMeta[]> => {
  const dados: ConversaGravada[] = JSON.parse(await fileService.read(await dirService.conversasIndicePath(auditId)));
  return ordenarConversas(dados.map(lerConversa));
};

const gravarIndice = async (auditId: string, conversas: ConversaMeta[]) => {
  await fileService.write(
    await dirService.conversasIndicePath(auditId),
    JSON.stringify(conversas.map(gravarConversa)),
  );
};

const lerMeta = async (auditId: string): Promise<AuditMeta> => {
  const data = JSON.parse(await fileService.read(await dirService.auditMetaPath(auditId)));
  return {
    id: data.id,
    name: data.name,
    docs: data.docs,
    date: new Date(data.date),
    conversas: await lerIndice(auditId),
  };
};

export const auditService = {
  /** Nome do usuário local, gravado em `general.json` na primeira execução. */
  async getUsername(): Promise<string | undefined> {
    const general = JSON.parse(
      await fileService.read(await dirService.generalDataPath()),
    );
    return typeof general.username === "string" ? general.username : undefined;
  },

  /** Perfil completo do auditor (`username` + campo opcional `profile` em `general.json`). */
  async getPerfil(): Promise<{
    nome: string;
    cargo: string;
    registro: string;
    organizacao: string;
    areaAtuacao: string;
    focoProfissional: string;
  }> {
    const general = JSON.parse(
      await fileService.read(await dirService.generalDataPath()),
    );
    const p = (general.profile && typeof general.profile === "object" ? general.profile : {}) as Record<string, unknown>;
    return {
      nome: typeof general.username === "string" && general.username.trim() ? general.username.trim() : "Inspector_401",
      cargo: typeof p.cargo === "string" ? p.cargo : "",
      registro: typeof p.registro === "string" ? p.registro : "",
      organizacao: typeof p.organizacao === "string" ? p.organizacao : "",
      areaAtuacao: typeof p.areaAtuacao === "string" ? p.areaAtuacao : "geral",
      focoProfissional: typeof p.focoProfissional === "string" ? p.focoProfissional : "",
    };
  },

  /** Atualiza `username` e `profile` em `general.json` preservando a lista de auditorias. */
  async salvarPerfil(perfil: {
    nome: string;
    cargo: string;
    registro: string;
    organizacao: string;
    areaAtuacao: string;
    focoProfissional: string;
  }): Promise<void> {
    const caminho = await dirService.generalDataPath();
    const general = JSON.parse(await fileService.read(caminho));
    const proximo = {
      ...general,
      username: perfil.nome.trim() || "Inspector_401",
      profile: {
        cargo: perfil.cargo.trim(),
        registro: perfil.registro.trim(),
        organizacao: perfil.organizacao.trim(),
        areaAtuacao: perfil.areaAtuacao,
        focoProfissional: perfil.focoProfissional.trim(),
      },
    };
    await fileService.write(caminho, JSON.stringify(proximo, null, 2));
  },

  async getAllResumed(): Promise<AuditMeta[]> {
    const general = JSON.parse(
      await fileService.read(await dirService.generalDataPath()),
    );
    return Promise.all((general.audits as string[]).map(lerMeta));
  },

  /**
   * A auditoria com a conversa `conversaId` aberta. Sem `conversaId` (ou com
   * uma que não existe mais), abre a tela de conversa nova.
   */
  async getAudit(auditId: string, conversaId?: string): Promise<Audit> {
    const meta = await lerMeta(auditId);
    const docs = JSON.parse(await fileService.read(await dirService.auditDocsPath(auditId)));

    const existe = conversaId && meta.conversas.some((c) => c.id === conversaId);
    const contents: AuditMessage[] = existe
      ? JSON.parse(await fileService.read(await dirService.conversaPath(auditId, conversaId)))
      : [];

    return { meta, docs, contents, ...(existe ? { conversaId } : {}) };
  },

  /** As mensagens de cada conversa da auditoria, por id (registro de consultas). */
  async todasAsMensagens(auditId: string): Promise<Map<string, AuditMessage[]>> {
    const conversas = await lerIndice(auditId);
    const pares = await Promise.all(
      conversas.map(
        async (c) =>
          [c.id, JSON.parse(await fileService.read(await dirService.conversaPath(auditId, c.id)))] as [
            string,
            AuditMessage[],
          ],
      ),
    );
    return new Map(pares);
  },

  /**
   * Cria a conversa a partir da primeira pergunta (que vira o título) e devolve
   * o índice atualizado. A conversa nasce vazia; a pergunta é gravada por
   * `logContent`, como as demais.
   */
  async criarConversa(auditId: string, primeiraPergunta: string): Promise<{ conversa: ConversaMeta; conversas: ConversaMeta[] }> {
    const agora = new Date();
    const conversa: ConversaMeta = {
      id: crypto.randomUUID(),
      titulo: tituloDaConversa([{ role: "user", content: primeiraPergunta }]),
      criada: agora,
      atualizada: agora,
    };

    await dirService.mkdir(await dirService.conversasDir(auditId));
    await fileService.write(await dirService.conversaPath(auditId, conversa.id), "[]");

    const conversas = ordenarConversas([conversa, ...(await lerIndice(auditId))]);
    await gravarIndice(auditId, conversas);
    return { conversa, conversas };
  },

  /** Grava a mensagem na conversa e a marca como a mais recente da auditoria. */
  async logContent(auditId: string, conversaId: string, msg: AuditMessage): Promise<ConversaMeta[]> {
    const contPath = await dirService.conversaPath(auditId, conversaId);
    const content: AuditMessage[] = JSON.parse(await fileService.read(contPath));
    content.push(msg);
    await fileService.write(contPath, JSON.stringify(content));

    const agora = new Date();
    const conversas = ordenarConversas(
      (await lerIndice(auditId)).map((c) => (c.id === conversaId ? { ...c, atualizada: agora } : c)),
    );
    await gravarIndice(auditId, conversas);
    return conversas;
  },

  /**
   * Diferenciais #4 e #5: grava o papel que o auditor escolheu para um documento
   * desta auditoria (`undefined` = volta ao papel padrão). Devolve a lista nova.
   */
  async definirPapel(auditId: string, nome: string, papel: PapelDoDocumento | undefined): Promise<AuditDoc[]> {
    const caminho = await dirService.auditDocsPath(auditId);
    const docs: AuditDoc[] = JSON.parse(await fileService.read(caminho));
    const novos = docs.map((d) => {
      if (d.name !== nome) return d;
      const { papel: _anterior, ...resto } = d;
      void _anterior;
      return papel ? { ...resto, papel } : resto;
    });
    await fileService.write(caminho, JSON.stringify(novos));
    return novos;
  },

  /** Apaga uma conversa. O acervo e as outras conversas da auditoria ficam. */
  async excluirConversa(auditId: string, conversaId: string): Promise<ConversaMeta[]> {
    const conversas = (await lerIndice(auditId)).filter((c) => c.id !== conversaId);
    await gravarIndice(auditId, conversas);
    await dirService.rmConversa(auditId, conversaId);
    return conversas;
  },

  /** Tira a auditoria da lista e apaga a pasta (acervo e todas as conversas). */
  async excluirAuditoria(auditId: string): Promise<void> {
    const generalDataPath = await dirService.generalDataPath();
    const general = JSON.parse(await fileService.read(generalDataPath));
    general.audits = (general.audits as string[]).filter((a) => a !== auditId);
    await fileService.write(generalDataPath, JSON.stringify(general));
    await dirService.rmAuditDir(auditId);
  },
};
