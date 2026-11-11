---
name: validar-etapa
description: Valida se um item, ID (GOV-x, ING-x, CHK-x, REC-x, CTX-x, PRM-x, BUG-x) ou etapa do roadmap do Brain-Docs (PROJECT_CONTEXT.md) está de fato concluído, aplicando o checklist de docs/VALIDATION_PROTOCOL.md. Use sempre que o usuário pedir para "validar", "verificar se terminou", "conferir se está pronto/concluído/funcionando" qualquer parte deste projeto, ou quando você mesmo estiver prestes a marcar uma etapa como concluída no PROJECT_CONTEXT.md. Não confunda com uma revisão de código isolada — esta skill obriga rodar o sistema de verdade, não só ler o código.
---

# Validar etapa — Brain-Docs

## Por que esta skill existe

Neste projeto, revisão estática de código **já provou ser insuficiente**: o bug do agente Pandas (`BUG-PANDAS-1/2/3` em `PROJECT_CONTEXT.md` §3) passou por leitura de código, `py_compile` e pela suíte `pytest` sem ser detectado — só apareceu ao rodar o backend de verdade com o Ollama real. A suíte de testes mocka exatamente a função que quebrava, então "os testes passam" não significa "está pronto". Esta skill existe para que nenhuma etapa seja declarada concluída sem ter sido de fato executada.

## Passo 0 — Ler o contexto antes de tudo

Leia, nesta ordem:
1. `PROJECT_CONTEXT.md` — para saber o que o item/etapa pedido significa, seu status atual, e o que ele depende.
2. `docs/VALIDATION_PROTOCOL.md` — para saber exatamente o checklist a aplicar.

Se o argumento recebido não corresponder a nenhum ID ou etapa listada em `PROJECT_CONTEXT.md` §3 ou §5, pergunte ao usuário qual item ele quer validar antes de prosseguir — não invente um escopo.

## Passo 1 — Identificar o tipo de mudança

Usando a tabela "Checklist por tipo de mudança" de `docs/VALIDATION_PROTOCOL.md`, classifique o item como: correção pontual isolada, mudança de chunking/embeddings/métrica, mudança de retrieval/prompt, feature nova, ou segurança/autenticação. Isso decide quais passos extras do checklist se aplicam — não pule essa classificação, ela muda o que "validado" significa para aquele item específico.

## Passo 2 — Executar o checklist completo

Siga `docs/VALIDATION_PROTOCOL.md` do início ao fim, na ordem: verificação estática → regressão automatizada (`pytest`) → **execução real** (Ollama rodando, backend rodando de verdade, cenário reproduzido com dados reais, não mock) → caminho feliz e caminho de falha → limpeza de artefatos de teste → atualização de documentação.

O passo de execução real é o que mais importa e o mais fácil de pular por pressa — não pule. Se o item exige reindexação, faça backup de `data/chromadb_store` e `data/parent_store` antes de qualquer alteração destrutiva.

Se, durante a execução real, você encontrar um problema que não estava no escopo original do item sendo validado (como aconteceu com os bugs do `pandas_calc.py`, descobertos ao validar a Onda 0), **não ignore e não tente corrigir silenciosamente fora do que foi pedido** — registre o achado, reporte ao usuário, e pergunte se deve ser corrigido agora ou registrado como pendência em `PROJECT_CONTEXT.md` §3/§6.

## Passo 3 — Atualizar o PROJECT_CONTEXT.md

Antes de encerrar, atualize:
- §3: status do item (✅/🟡/❌/🚫) com uma nota curta apontando a evidência (não só "ok").
- §7: se a validação revelou uma decisão de arquitetura nova ou uma mudança de rumo, registre com data.
- §8: uma linha de changelog descrevendo o que foi validado e quando.

Isto não é opcional — é a garantia de que a próxima sessão (sua, ou do Antigravity/Gemini) não repita trabalho nem assuma um estado desatualizado.

## Passo 4 — Relatório final

Produza o relatório exatamente no formato de "Formato de relatório ao encerrar uma etapa" em `docs/VALIDATION_PROTOCOL.md`: o que foi implementado, como foi validado (comando/cenário real, não "deveria funcionar"), resultado observado (colado, não parafraseado), qualquer achado fora de escopo, e confirmação de regressão ausente.
