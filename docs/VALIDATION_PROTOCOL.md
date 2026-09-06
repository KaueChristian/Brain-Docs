# Protocolo de Validação — Brain-Docs

> Referenciado por `PROJECT_CONTEXT.md` (§5, roadmap) e pela skill `validar-etapa`. Tool-agnostic — vale para qualquer agente de IA ou pessoa que declare uma etapa "concluída".

## Princípio central

**Revisão estática de código nunca é suficiente para declarar algo concluído neste projeto.** Motivo documentado: o bug `BUG-PANDAS-1/2/3` (ver `PROJECT_CONTEXT.md` §3) passou por revisão de código, `py_compile` e pela suíte de testes automatizados sem ser detectado — só apareceu ao rodar o sistema de ponta a ponta com o Ollama real. A suíte de testes mocka exatamente a função que quebrava. **Toda etapa exige pelo menos um teste de execução real** (LLM real, dados reais, não mock) antes de ser marcada como concluída em `PROJECT_CONTEXT.md`.

## Checklist obrigatório, em ordem

Aplicar todos os passos que forem relevantes para o tipo de mudança (nem toda mudança passa por todos — ver §"Checklist por tipo de mudança" abaixo).

### 1. Verificação estática
- [ ] O código compila/type-checa sem erro (`py_compile` para Python; `tsc --noEmit` para o frontend).
- [ ] Nenhum import quebrado, nenhuma referência a função/variável removida.
- [ ] Grep de confirmação: se a mudança remove um comportamento (ex.: uma truncagem, um `TODO`), confirmar via `grep` que ele de fato não existe mais no arquivo final — não confiar só na memória do diff aplicado.

### 2. Regressão automatizada
- [ ] Rodar a suíte `pytest` completa (`backend/tests/`) antes e depois da mudança.
- [ ] Qualquer teste que passe a falhar precisa ser investigado: é uma regressão real, ou o teste estava testando o comportamento errado (mock desatualizado)? Registrar a conclusão em `PROJECT_CONTEXT.md` §6 (débitos técnicos) se for o segundo caso — nunca simplesmente ignorar uma falha nova sem registrar por quê.
- [ ] Se a mudança adiciona comportamento nunca coberto por teste (ex.: um guard de segurança), adicionar um teste novo que o exercite de verdade (ver o padrão em `tests/test_auth_guard.py`: desliga o override de autenticação para provar que a proteção real está ativa, não só o mock).

### 3. Execução real — o passo que não pode ser pulado
- [ ] Ollama rodando localmente (`curl http://localhost:11434/api/tags` deve responder).
- [ ] Backend subido de verdade (`uvicorn`/`python main.py`), não só importado em processo.
- [ ] Reproduzir o cenário exato que a mudança pretende corrigir ou habilitar, com uma chamada real (via `curl` com cookie de sessão real, ou via TestClient com `raise_server_exceptions=True` para capturar o traceback completo se algo quebrar).
- [ ] Ler a resposta real, não assumir que "não deu erro" = "está correto". Para mudanças de precisão (chunking, retrieval, prompt), inspecionar o conteúdo da resposta e das fontes citadas, não só o status HTTP.
- [ ] Quando a mudança envolve reindexação (Etapa 1 do roadmap): fazer backup de `data/chromadb_store` e `data/parent_store` antes de apagar (`cp -r ... .bak-$(date +%Y%m%d)`), e remedir as métricas que motivaram a mudança (ex.: tamanho de chunk em tokens, `hnsw:space` no `chroma.sqlite3`) depois da reindexação, com um script, não de olho.

### 4. Teste do caminho feliz E do caminho de falha
- [ ] Um cenário onde a mudança deveria funcionar (caminho feliz).
- [ ] Um cenário onde o sistema deveria se recusar/abster-se/falhar com segurança (ex.: pergunta sem cookie deve dar 401; pergunta sem evidência no contexto deve abster-se, não inventar). Um sistema de auditoria que só é testado no caminho feliz não está validado — o valor dele está exatamente em como se comporta na ausência de certeza.

### 5. Limpeza
- [ ] Remover contas de teste, arquivos de teste e vetores de teste criados durante a validação (não deixar lixo em `data/braindocs.db`, `data/chromadb_store`, `data/raw_pdfs`).
- [ ] Parar servidores de teste que não devem continuar rodando (checar `netstat -ano` na porta relevante — no Windows, um processo pai morto pode deixar um processo filho de multiprocessing órfão ainda segurando a porta; verificar de verdade que ela foi liberada, não só que o comando de kill "teve sucesso").

### 6. Atualização de documentação
- [ ] Atualizar `PROJECT_CONTEXT.md` §3 (status do item), §7 (log de decisões, se foi uma escolha de arquitetura) e §8 (changelog) — no mesmo momento em que a etapa é fechada, não depois.

## Checklist por tipo de mudança

| Tipo de mudança | Passos obrigatórios além do básico (1–2) |
|---|---|
| Correção pontual isolada (ex.: Onda 0, bugs avulsos) | 3 (cenário específico do bug) + 5 |
| Mudança de chunking/embeddings/métrica (exige reindexação) | 3 completo com backup + remedição de métricas + 4 + 5 |
| Mudança de retrieval/prompt (precisão factual) | 3 + 4 com um pequeno gabarito de perguntas (mínimo 10, com resposta conhecida e pelo menos 3 fora de escopo) para medir taxa de acerto/abstenção antes vs. depois |
| Feature nova (completude, reconciliação em lote, versionamento temporal) | 3 + 4 com um cenário sintético controlado onde o resultado correto é conhecido de antemão (ex.: planilha com divergência plantada manualmente) — sem isso não há como saber se "funcionou" além de "não quebrou" |
| Segurança/autenticação | 3 com teste explícito de acesso negado (não só acesso permitido) |

## Formato de relatório ao encerrar uma etapa

Ao final da validação, reportar (para o usuário, e para `PROJECT_CONTEXT.md`):
1. O que foi implementado, arquivo por arquivo.
2. Como foi validado — comando/cenário real usado, não "deveria funcionar porque o código está correto".
3. Resultado observado (colar a saída relevante, não parafrasear).
4. Qualquer coisa nova encontrada durante a validação que não estava no escopo original (como os bugs do `pandas_calc.py`) — nunca omitir, mesmo que pareça fora de escopo. Registrar em `PROJECT_CONTEXT.md` mesmo que não seja corrigida na hora.
5. Regressões confirmadas ausentes (resultado do passo 2).
