# Rascunho do post (LinkedIn)

Imagens, nesta ordem: `01_capa_linkedin.png`, `02_leitor_destaque.png`, `03_ceticismo_escuro.png` (1200x627, formato recomendado do LinkedIn). Suba as 3 como carrossel de imagens no mesmo post.

---

Acabei de apresentar o meu TCC de Engenharia de Software e agora ele é público: o Brain-Docs.

É um sistema de auditoria de documentos com IA que roda 100% na máquina do usuário (Ollama, sem nuvem). Pensei nele para auditores e times de compliance, que não podem mandar contrato, edital e balancete para um serviço externo.

Chat com PDF qualquer ferramenta faz. O que me interessou foi o que um chat genérico não garante:

→ Toda citação abre no trecho exato do PDF, destacado, com o motivo do desvio ao lado.
→ Norma revogada vira desvio: o sistema sabe que uma resolução estava em vigor em 2015 e não está em 2021, e mostra a frase do documento de onde tirou isso.
→ Se a pergunta cita uma norma que não existe no acervo, ele se abstém em vez de inventar.
→ "Todas as cláusulas sobre X" é varredura completa, não top-k por similaridade.
→ Cada consulta gera um dossiê com selo SHA-256 e pode ser reexecutada para medir o determinismo.

A ideia que costura tudo: o que o modelo não faz bem, o código faz. Conta, conferência de citação, vigência e anonimização são código determinístico. O modelo só redige, e o que ele cita é conferido depois.

Stack: Python/FastAPI, React + TypeScript, Electron, ChromaDB, docTR para OCR.

Código e documentação no GitHub: https://github.com/KaueChristian/Brain-Docs
Portfólio: https://kauechristian.github.io

Feedback de quem trabalha com auditoria ou RAG é muito bem-vindo.

#engenhariadesoftware #IA #RAG #LLM #auditoria #compliance #LGPD #TCC
