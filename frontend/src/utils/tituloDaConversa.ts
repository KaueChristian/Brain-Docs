/*
 * Sem dependência de navegador nem de Node: usado pela tela (conversa nova) e
 * pelo processo principal do Electron (migração das auditorias antigas).
 */

const TITULO_MAX = 80;

/** O título de uma conversa é a primeira pergunta, numa linha só. */
export const tituloDaConversa = (mensagens: { role: string; content: string }[]) => {
  const pergunta = mensagens.find((m) => m.role === "user")?.content ?? "";
  const linha = pergunta.replace(/\s+/g, " ").trim();
  if (!linha) return "Conversa";
  return linha.length > TITULO_MAX ? `${linha.slice(0, TITULO_MAX - 1).trimEnd()}…` : linha;
};
