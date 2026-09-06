# Instruções para o Claude Code neste repositório

**Leia `PROJECT_CONTEXT.md` inteiro antes de qualquer trabalho neste projeto.** Ele é a fonte única de verdade sobre o que o Brain-Docs é, o que já está implementado (com evidência de teste real, não suposição), e o que falta. Este arquivo aqui só existe porque o Claude Code lê `CLAUDE.md` automaticamente — todo o conteúdo real está em `PROJECT_CONTEXT.md`, não duplique nada aqui.

Antes de declarar qualquer etapa do roadmap (`PROJECT_CONTEXT.md` §5) como concluída, siga `docs/VALIDATION_PROTOCOL.md` — ou invoque a skill `/validar-etapa`.

**Regra que não é opcional:** ao terminar qualquer mudança de código relevante, atualize `PROJECT_CONTEXT.md` (status em §3, decisão em §7 se for arquitetural, entrada em §8) na mesma sessão. Este projeto é desenvolvido em paralelo por múltiplos agentes de IA (Claude Code + Antigravity/Gemini) — um documento de contexto desatualizado engana o próximo agente que ler, humano ou não.
