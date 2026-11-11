# Instruções para agentes de IA neste repositório

> Nota: este arquivo segue a convenção emergente `AGENTS.md`, adotada por várias ferramentas agênticas de código. Não há confirmação de que o Antigravity especificamente carrega este nome de arquivo de forma automática — vale conferir na documentação dele. Se o nome esperado for outro, duplique este ponteiro com o nome correto (o conteúdo deve ser idêntico).

**Leia `PROJECT_CONTEXT.md` inteiro antes de qualquer trabalho neste projeto.** É a fonte única de verdade sobre o que o Brain-Docs é, o que já está implementado (com evidência de teste real), e o que falta implementar. Não assuma o estado do projeto a partir do código sozinho ou dos documentos em `documentacao_projeto/` — aquele diretório descreve o *planejamento original*, que diverge do estado real em vários pontos já mapeados em `PROJECT_CONTEXT.md` §4.

Antes de declarar qualquer etapa do roadmap (`PROJECT_CONTEXT.md` §5) como concluída, siga o checklist em `docs/VALIDATION_PROTOCOL.md`. Revisão estática de código não é suficiente neste projeto — já foram encontrados bugs que só apareceram ao rodar o sistema de verdade com o Ollama real (ver `PROJECT_CONTEXT.md` §3, bugs avulsos do agente Pandas).

**Regra que não é opcional:** ao terminar qualquer mudança de código relevante, atualize `PROJECT_CONTEXT.md` (status em §3, decisão em §7 se for arquitetural, entrada em §8) antes de encerrar a sessão. Este projeto é desenvolvido em paralelo por múltiplos agentes de IA — um documento de contexto desatualizado engana o próximo agente que ler.
