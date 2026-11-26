import { useCallback, useRef, useState } from "react";
import { useAuditsResumed } from "@/context/AuditsResumedContext";
import { useCurrentAudit } from "@/context/CurrentAuditContext";
import {
  apiService,
  IngestCancelledError,
  IngestFailedError,
  INGEST_EXTENSIONS,
} from "@/services/apiService";
import { dirService } from "@/services/dirService";
import { fileService } from "@/services/fileService";
import type { AuditDoc, AuditMeta } from "@/types/audit";

export type EstadoImportacao = "esperando" | "indexando" | "cancelando";

export interface ItemImportacao {
  id: string;
  /** Auditoria em que o arquivo foi importado (a fila sobrevive à troca de auditoria). */
  auditId: string;
  nome: string;
  caminho: string;
  estado: EstadoImportacao;
}

const extensao = (nome: string) => nome.split(".").pop()?.toLowerCase() ?? "";

/** Falha de rede vira instrução; as demais mantêm a mensagem do backend. */
export const mensagemDeFalha = (err: unknown) =>
  err instanceof TypeError
    ? "o sistema ainda não está pronto. Aguarde alguns instantes e tente novamente."
    : (err as Error).message;

/**
 * Importação de documentos em fila.
 *
 * Vários arquivos podem ser escolhidos de uma vez, e mais podem ser acrescentados
 * com a fila já rodando. Eles são indexados UM POR VEZ: o gargalo é o OCR (CPU) e
 * o modelo de embeddings (Ollama), que não ganham nada em paralelo, e assim cada
 * item continua podendo ser cancelado sem afetar os outros (o backend cancela por
 * nome de arquivo).
 *
 * A fila é mantida num `ref` (fonte da verdade, lida pelo laço assíncrono) e
 * espelhada em estado só para a tela redesenhar; ler o estado de dentro do laço
 * traria o valor de quando ele começou.
 */
export const useImportacao = ({
  aplicarRemocao,
}: {
  /** Reflete na tela a saída de um documento do acervo (ver `SideBar`). */
  aplicarRemocao: (nome: string) => Promise<void>;
}) => {
  const { setCurrentAudit } = useCurrentAudit();
  const { setAuditsResumed } = useAuditsResumed();

  const [fila, setFila] = useState<ItemImportacao[]>([]);
  const [erros, setErros] = useState<string[]>([]);

  const filaRef = useRef<ItemImportacao[]>([]);
  const rodando = useRef(false);
  // O cancelamento pode chegar ao backend antes de a indexação começar; nesse
  // caso a importação termina "com sucesso" e este conjunto avisa que o arquivo
  // precisa ser removido em seguida.
  const cancelados = useRef(new Set<string>());

  const atualizarFila = (fn: (f: ItemImportacao[]) => ItemImportacao[]) => {
    filaRef.current = fn(filaRef.current);
    setFila(filaRef.current);
  };

  const registrarErro = useCallback((mensagem: string) => {
    setErros((atuais) => [...atuais, mensagem]);
  }, []);

  const limparErros = useCallback(() => setErros([]), []);

  const registrarNaAuditoria = async (item: ItemImportacao, paginas?: number) => {
    const auditDoc: AuditDoc = {
      id: crypto.randomUUID(),
      name: item.nome,
      ...(extensao(item.nome) === "pdf" && paginas ? { paginas } : {}),
    };

    const metaPath = await dirService.auditMetaPath(item.auditId);
    const docsPath = await dirService.auditDocsPath(item.auditId);

    const docs: AuditDoc[] = JSON.parse(await fileService.read(docsPath));
    // Reimportar o mesmo nome substitui a entrada: o índice é por nome de
    // arquivo, então duas entradas apontariam para o mesmo documento e
    // remover uma deixaria a outra sem nada por trás.
    const jaListado = docs.findIndex((d) => d.name === auditDoc.name);
    if (jaListado >= 0) docs[jaListado] = { ...auditDoc, id: docs[jaListado].id };
    else docs.push(auditDoc);
    await fileService.write(docsPath, JSON.stringify(docs));

    const meta: AuditMeta = JSON.parse(await fileService.read(metaPath));
    meta.docs = docs.length;
    await fileService.write(metaPath, JSON.stringify(meta));

    // Atualiza a auditoria aberta e a contagem na lista.
    setCurrentAudit((atual) =>
      atual?.meta.id === item.auditId
        ? { ...atual, docs, meta: { ...atual.meta, docs: docs.length } }
        : atual,
    );
    setAuditsResumed((lista) =>
      lista.map((a) => (a.id === item.auditId ? { ...a, docs: docs.length } : a)),
    );
  };

  const importarUm = async (item: ItemImportacao) => {
    try {
      const ingestao = await apiService.ingest(item.caminho, item.nome);

      if (cancelados.current.has(item.id)) {
        await apiService.removerDocumento(item.nome);
        await aplicarRemocao(item.nome);
        return;
      }

      await registrarNaAuditoria(item, ingestao.pages_processed);
    } catch (err: unknown) {
      if (err instanceof IngestCancelledError) {
        // O backend purgou o que havia entrado; uma entrada antiga de mesmo
        // nome (reimportação) ficaria apontando para um documento que não existe.
        await aplicarRemocao(item.nome).catch(console.error);
      } else {
        console.error(err);
        if (err instanceof IngestFailedError) await aplicarRemocao(item.nome).catch(console.error);
        registrarErro(`${item.nome}: ${(err as Error).message}`);
      }
    }
  };

  /** Esvazia a fila. Um item que falha ou é cancelado não interrompe os seguintes. */
  const processar = async () => {
    if (rodando.current) return;
    rodando.current = true;
    try {
      for (;;) {
        const item = filaRef.current.find((i) => i.estado === "esperando");
        if (!item) break;

        atualizarFila((f) => f.map((i) => (i.id === item.id ? { ...i, estado: "indexando" } : i)));
        await importarUm(item);
        atualizarFila((f) => f.filter((i) => i.id !== item.id));
        cancelados.current.delete(item.id);
      }
    } finally {
      rodando.current = false;
    }
  };

  /** Abre o seletor (vários arquivos) e enfileira o que foi escolhido. */
  const importar = async (auditId: string) => {
    const escolha = await fileService.shallowOpenMany({
      filters: [{ name: "Documentos e planilhas", extensions: INGEST_EXTENSIONS }],
    });
    if (escolha.canceled || escolha.files.length === 0) return;

    setErros([]);
    const novos: ItemImportacao[] = [];
    for (const arquivo of escolha.files) {
      // O índice e a trava do backend são por NOME: dois itens com o mesmo nome
      // (mesmo vindos de pastas diferentes) disputariam o mesmo documento.
      const repetido =
        filaRef.current.some((i) => i.nome === arquivo.fileName) ||
        novos.some((i) => i.nome === arquivo.fileName);
      if (repetido) {
        registrarErro(`${arquivo.fileName}: já está na fila de importação.`);
        continue;
      }
      novos.push({
        id: crypto.randomUUID(),
        auditId,
        nome: arquivo.fileName,
        caminho: arquivo.filePath,
        estado: "esperando",
      });
    }
    if (novos.length === 0) return;

    atualizarFila((f) => [...f, ...novos]);
    void processar();
  };

  /**
   * Item esperando: sai da fila, sem tocar no backend. Item indexando: o backend
   * para a indexação e apaga o que ela gravou; a resposta só volta depois disso.
   */
  const cancelar = async (item: ItemImportacao) => {
    if (item.estado === "cancelando") return;

    if (item.estado === "esperando") {
      atualizarFila((f) => f.filter((i) => i.id !== item.id));
      return;
    }

    cancelados.current.add(item.id);
    atualizarFila((f) => f.map((i) => (i.id === item.id ? { ...i, estado: "cancelando" } : i)));
    try {
      await apiService.removerDocumento(item.nome);
    } catch (err: unknown) {
      cancelados.current.delete(item.id);
      atualizarFila((f) => f.map((i) => (i.id === item.id ? { ...i, estado: "indexando" } : i)));
      registrarErro(`Não foi possível cancelar ${item.nome}: ${mensagemDeFalha(err)}`);
    }
  };

  return { fila, erros, importar, cancelar, registrarErro, limparErros };
};
