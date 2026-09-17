# Brain-Docs — Contexto do Projeto

> **Este é o documento de referência único do projeto.** Qualquer agente de IA (Claude, Gemini/Antigravity, ou outro) e qualquer pessoa que assuma trabalho neste repositório deve ler este arquivo antes de tocar em qualquer código. Ele descreve o que o projeto **deveria ser**, o que ele **é hoje** (com evidência, não suposição), e o que falta para fechar essa distância.
>
> **Regra de manutenção — não opcional:** toda mudança de código relevante (uma correção, uma feature, uma decisão de arquitetura) precisa atualizar a seção correspondente deste arquivo **no mesmo commit ou na mesma sessão** em que o código muda. Um doc de contexto desatualizado é pior que nenhum doc — ele engana em vez de orientar. Se você (agente ou humano) fez uma mudança e não sabe onde registrá-la aqui, pare e pergunte antes de seguir, não deixe para depois.

---

## 1. O que o Brain-Docs é para ser

**Contexto:** TCC de graduação, prazo de defesa em **novembro**. Autor: Kaue Christian. Desenvolvimento acontece com múltiplos agentes de IA em paralelo (Claude Code + Antigravity/Gemini) — é por isso que este arquivo existe: para que nenhuma das ferramentas trabalhe com uma versão desatualizada ou incompleta da realidade do projeto.

**Problema real que o projeto ataca:** auditores e times de compliance lidam com dois acervos ao mesmo tempo — documentos não estruturados (editais, normas, contratos em PDF, muitas vezes digitalizados e de baixa qualidade óptica, às vezes **defasados/revogados**) e dados estruturados (balancetes, despesas, folhas de pagamento em CSV/JSON). O trabalho de auditoria exige cruzar os dois, e isso é frágil quando feito com LLMs de forma ingênua:
- LLMs não são confiáveis para aritmética (alucinação numérica é inaceitável em auditoria).
- Fatiamento de texto ingênuo destrói contexto jurídico (uma cláusula no início de um edital pode reger disposições páginas depois).
- **Uma IA de propósito geral (ChatGPT, Gemini, "eu mesmo") já faz "chat com PDF" — isso não é o diferencial do projeto.** O diferencial só existe se o sistema garantir coisas que um RAG genérico não garante por padrão. Ver §2.

**Público-alvo:** auditores independentes e times de compliance/controladoria em ambientes onde o sigilo dos dados impede uso de LLMs em nuvem.

**Decisão de arquitetura já tomada (irrevogável para este projeto):** execução 100% local via Ollama (LLM + embeddings), React/FastAPI, ChromaDB local. Uma proposta alternativa em nuvem (Gemini + Streamlit) foi avaliada e descartada — está preservada em `documentacao_projeto/` como histórico, não é para ser retomada.

**Requisito funcional formal — rastreabilidade visual (definido em 05/09/2026, elevado de "parte final do MVP" para requisito obrigatório):** toda citação que o sistema faz precisa ser **visualmente verificável em um clique**, não só declarada em texto. Concretamente, dois comportamentos são obrigatórios, não opcionais:
1. **Navegação e destaque por citação:** ao responder citando um arquivo/página, o visualizador de PDF deve automaticamente abrir naquele arquivo, ir para a página citada, e destacar visualmente o trecho exato de onde a informação veio — não basta abrir a página, o parágrafo/frase específico precisa ficar marcado.
2. **Destaque de divergência com justificativa sobreposta:** quando o sistema aponta uma não conformidade (ex.: uma citação normativa que não existe na base de referência, ou uma cláusula descumprida), o trecho problemático deve ser destacado no PDF com uma anotação visual próxima explicando o motivo — o usuário não deveria precisar voltar ao chat para entender por que aquele trecho foi sinalizado.

Este requisito está diretamente ligado aos diferenciais #4 e #5 (§2): a "citação inexistente" é a materialização visual do ceticismo ativo (#5), e a comparação entre um documento e um "documento-modelo" de referência estende o diferencial #4 (reconciliação) de planilha-vs-norma para **documento-vs-documento**. Ver §5, Etapa 4, para o desenho técnico completo — a implementação depende de captura de coordenadas geométricas no backend (que hoje não existe) e de saída estruturada do LLM (que hoje é texto livre em markdown), então não é só trabalho de frontend.

---

## 2. Os 5 diferenciais que decidem se isso é "ferramenta de auditoria" ou "chat com PDF genérico"

Definidos em sessão de trabalho (04–05/09/2026), depois de constatar que a implementação atual, por si só, não se distingue de um RAG genérico. **Nenhum dos 5 está implementado ainda** — são o objetivo das próximas etapas (§5).

| # | Diferencial | Por que uma IA genérica não faz isso de graça |
|---|---|---|
| 1 | **Completude** — busca exaustiva/determinística sobre um tema, não só top-k por similaridade | Busca vetorial otimiza relevância, não cobertura. Auditoria exige "todas as cláusulas sobre X, sem exceção" |
| 2 | **Versionamento temporal** — noção de vigência/revogação de normas, aplicar a versão certa à data da transação | RAG genérico trata todo documento como igualmente "atual" |
| 3 | **Determinismo e reprodutibilidade como produto** — toda resposta logada, rastreável, reexecutável | Chat genérico não se importa em provar depois como chegou numa resposta |
| 4 | **Reconciliação em lote** — checar todas as linhas de uma planilha contra a norma de uma vez, relatório de divergências; **estendido em 05/09/2026 para incluir comparação documento-vs-documento** (ex.: um relatório de auditoria contra um documento-modelo, seção a seção) | Chat genérico responde uma pergunta por vez, e não compara dois documentos inteiros entre si |
| 5 | **Ceticismo ativo / detecção de ausência** — sinalizar o que a norma exige e não está evidenciado, não só responder ao que foi perguntado. Exemplo concreto que define o critério de aceite: apontar uma citação normativa que **não existe** na base de referência, não apenas uma cláusula descumprida | RAG genérico é passivo: só responde ao que é perguntado, não audita a própria citação |

> Requisito funcional associado (§1): ambos os diferenciais acima precisam ter **presença visual no PDF**, não só textual no chat — ver "rastreabilidade visual" em §1 e Etapa 4 em §5.

---

## 3. Estado atual — por item, com evidência

Convenção de ID herdada da auditoria original (04/09/2026, commit `a83fb5c`): `GOV` (governança/segurança), `ING` (ingestão), `CHK` (chunking/embeddings), `REC` (recuperação vetorial), `CTX` (contexto/Ollama), `PRM` (prompt).

**Legenda de status:** ✅ Concluído e validado ao vivo · 🟡 Parcial · ❌ Não implementado · 🚫 Bug confirmado

### Onda 0 — Contenção (✅ concluída e validada em 05/09/2026)

| ID | Item | Status | Nota |
|---|---|---|---|
| GOV-1 | Tracing LangSmith desativado | ✅ | `.env`: `LANGCHAIN_TRACING_V2=false`; chave antiga deve ser rotacionada manualmente no painel do LangSmith |
| GOV-2 | Autenticação nas rotas `/api` | ❌ Removido | Removido a pedido do autor em 14/09/2026: sistema simplificado para uso desktop local monousuário sem fricção de login. Telas de login/registro e guards eliminados |
| GOV-3 | `SECRET_KEY` fora do código + CORS restrito | ✅ | `JWT_SECRET_KEY` via `.env`; `FRONTEND_ORIGIN` substitui `allow_origins=["*"]` |
| ING-3 | Truncagem silenciosa de documentos longos removida | ✅ | `pdf_parser.py`/`txt_parser.py`: removido `docs[:100]`/`docs[:200]`. **Validado ao vivo em 06/09/2026** com PDF sintético de 120 páginas: `pages_processed: 120`, 120/120 marcadores únicos indexados, incluindo as 20 páginas acima do antigo limite |
| PRM-1 | Prompt fiduciário do auditor ligado ao fluxo real | ✅ | `ai_engine/prompts.py` religado; validado ao vivo — resposta real do Ollama saiu com as 4 seções (Parecer/Base Normativa/Desvios Materiais/Relação de Evidências). Reforçado em 06/09/2026 (ver PRM-4/PRM-5 abaixo) |
| CTX-4 | Fallback do roteador (TABULAR sem planilha → SEMANTIC) | ✅ | Validado com mock de `get_all_dataframes()` vazio |

### Bugs avulsos encontrados durante verificação ao vivo (fora do escopo original da auditoria)

| ID | Item | Status | Nota |
|---|---|---|---|
| BUG-PANDAS-1 | `create_pandas_dataframe_agent` quebrava com `ValueError` (`suffix` exige `include_df_in_prompt=None` na versão instalada de `langchain_experimental`) | ✅ | Corrigido em `pandas_calc.py` |
| BUG-PANDAS-2 | Mesmo agente quebrava com "Prompt missing required variables: agent_scratchpad" | ✅ | `suffix` agora inclui o scaffold `Begin!\nQuestion: {input}\n{agent_scratchpad}` |
| BUG-PANDAS-3 | Agente tentava reler CSV do disco (`pd.read_csv('test.csv')`) em vez de usar a variável `df`/`df1`/`df2` já carregada em memória, alucinando dados fictícios | ✅ | Instrução explícita adicionada ao `suffix` proibindo releitura de arquivo |
| BUG-PANDAS-4 | Com **múltiplos** dataframes carregados ao mesmo tempo, o modelo (`llama3.1:8b`) às vezes confunde qual dataframe tem as colunas certas e erra o cálculo | 🟡 Mitigado | A não convergência em si permanece (limitação do modelo 8B), mas o **efeito visível ao usuário foi corrigido** — ver `BUG-TAB-1` abaixo. Solução definitiva depende de um passo de seleção do dataframe relevante antes de acionar o agente (Etapa 6) |

### Achados da validação severa de 06/09/2026 (todos corrigidos e validados ao vivo)

Encontrados ao rodar o sistema de ponta a ponta com Ollama real, procurando especificamente bugs de precisão e de qualidade de resposta. **Nenhum deles aparecia em revisão estática nem na suíte `pytest`.**

| ID | Item | Status | Evidência |
|---|---|---|---|
| BUG-COND-1 | A pergunta passa por reescrita da LLM (`get_condensed_question`) antes da busca, e essa reescrita alimentava também os **filtros determinísticos** de página/arquivo. A LLM introduzia palavras que o usuário nunca escreveu, criando falso positivo no `detect_filename_mention` | ✅ Corrigido | Reproduzido: `"o que diz a pagina 45?"` (sem citar arquivo) virou `"O que a página 45 do documento relata..."` → filtro travou em `documento.pdf` → **a página 45 do `GOVERNANÇA.pdf` sumiu silenciosamente do contexto**. Correção: `retrieve_relevant_documents(..., filter_query=)` recebe a pergunta ORIGINAL. Validado: GOVERNANÇA.pdf voltou ao contexto |
| BUG-BM25-1 | Tokenização do BM25 (`text.split()`) mantinha pontuação grudada e não normalizava acento/caixa, tornando **inencontrável qualquer termo no fim de uma frase** | ✅ Corrigido | Reproduzido com termo literal único: `retrieve_relevant_documents("ING3MARCADOR0115")` devolvia 10 documentos, **nenhum contendo o termo**, porque o índice tinha o token `"ING3MARCADOR0115."` (com ponto). Correção: `bm25_preprocess()` em `vector_ops.py` — normaliza acento/caixa, tokeniza alfanumérico, preserva e fatia códigos como `1.203/2019`. Validado: termo literal encontrado; `"clausula"` sem acento passou a acertar a `CLÁUSULA` correta (antes devolvia "DS5 – Assegurar a Segurança") |
| BUG-PRM-2 | O modelo **aceitava a premissa falsa da pergunta**: perguntado sobre norma inexistente na base, afirmava fatos sobre o conteúdo dela e ainda inventava "desvio material" com conhecimento externo | ✅ Corrigido | Antes: *"A Resolução CFC não menciona nada sobre segregação de funções"* + desvio inventado. Instrução em prosa **não bastou** (o 8B obedecia numa seção e ignorava em outra). Correção: guarda-corpo **determinístico** `detectar_referencias_nao_evidenciadas()` em `prompts.py`, que confere as normas citadas contra o contexto ANTES da chamada à LLM e injeta bloco de alerta imperativo. Depois: *"Não é possível verificar... pois ela não consta na base documental fornecida"* + Desvios: *"Citação inexistente na base documental fornecida"* — exatamente o comportamento previsto no requisito visual (§1) |
| BUG-TAB-1 | Quando o agente Pandas não convergia, a string técnica do LangChain `"Agent stopped due to iteration limit or time limit."` chegava **em inglês, como se fosse o parecer de auditoria**, com `sources: []` | ✅ Corrigido | Reproduzido com "Qual o valor total do contrato com a empresa XPTO Soluções Ltda?". Correção: `_agente_nao_convergiu()` em `pandas_calc.py` converte em abstenção explícita em português. Validado ao vivo |
| BUG-COND-2 | A reescrita da LLM ia crua para a busca, incluindo preâmbulos ("Pergunta independente: ...") e explicações longas, poluindo o embedding | ✅ Corrigido | `_sanitize_condensed()` em `routes.py`: remove preâmbulo/aspas, usa a primeira linha útil e descarta a paráfrase quando desproporcionalmente longa (sinal de que a LLM explicou em vez de reformular). 4/4 casos validados |

### Onda 1 / Etapa 1 — Migração de índice (✅ concluída e validada em 10/09/2026; ✅ **revalidada em 11/09/2026 sob Python 3.12**)

Reindexação completa executada com `backend/tools/reindex.py --limpar`. Métricas medidas com `backend/tools/index_metrics.py` antes e depois (JSON preservado em `data/cache/metrics_BEFORE.json` e `metrics_AFTER.json`), conforme exige o `docs/VALIDATION_PROTOCOL.md` §3.

> **Revalidação de 11/09/2026 (troca de runtime 3.14 → 3.12).** O acervo foi reindexado **do zero** no venv 3.12 e remedido (`data/cache/metrics_PY312.json`). Resultado: **47 dos 48 documentos-pai saíram byte a byte idênticos** aos gerados sob 3.14; o 48º difere em 2 caracteres e é justamente o pai que contém as duas páginas que passam por OCR (docTR/torch 2.14), não por mudança de chunking. Todas as métricas de cabeçalho são idênticas (cosseno, 545 vetores, 48 pais, mediana 1.505, máx. 1.927, 25/48 na faixa, 0% degenerados, 0% lixo, 100% com coordenadas, cardinalidade dos metadados). As únicas diferenças no JSON são o desempate arbitrário do "top 3" entre categorias com contagem 1 (`RESOLUCAO` vs. `CONTRATO`). **O pipeline de ingestão é estável entre as duas versões de Python.**

| Métrica | Antes | Depois |
|---|---|---|
| `hnsw:space` | *(não configurado → L2)* | `cosine` |
| Documentos-pai | 327 | 48 |
| Tokens por pai (mediana) | 217 | **1.505** |
| Tokens por pai (máx.) | 1.010 | 1.927 |
| Pais dentro de 1.500–2.000 tokens | 0/327 | 25/48 |
| Fragmentos degenerados | 14,1% | **0,0%** |
| Lixo tipográfico (docs >2%) | 13,8% | **0,0%** |
| Pais com coordenadas capturadas | 0,0% | **100,0%** |
| Valores distintos de `tipo_documento` | 1 (constante) | 4 |
| Valores distintos de `jurisdicao` | 1 (constante) | 3 |

| ID | Item | Status | Nota |
|---|---|---|---|
| REC-1 | Métrica de similaridade é L2, deveria ser cosseno | ✅ | `collection_metadata={"hnsw:space": ...}` em `get_vector_store()`. Confirmado no `chroma.sqlite3` reconstruído: `hnsw:space=cosine`. **Só vale em coleção criada do zero** — o Chroma ignora o parâmetro em coleção existente, e é por isso que a etapa exigia reindexação e não troca de config |
| CHK-1 | Chunk-pai 4,3× menor que a especificação | ✅ | Mediana passou de 217 para 1.505 tokens. **A causa registrada na auditoria (`length_function=len`) estava incompleta** — ver §7, decisão de 10/09/2026: o gargalo real era uma página por `Document`, que prendia o pai ao tamanho da página. Corrigido concatenando as páginas do arquivo antes do fatiamento (`chunker.construir_documentos_pai`) e passando `parent_splitter=None` ao retriever |
| CHK-2 | Splitter não reconhece estrutura normativa (Art./§/Cláusula) | ✅ | `NORMATIVE_SEPARATORS` em `chunker.py` (Capítulo > Título > Seção > Cláusula > Artigo > § > inciso > alínea). Validado no PDF real do corpus de validação: **3/3 pontos de corte do edital caíram em fronteira normativa** (`CAPÍTULO III`, `Art. 14º`, `Art. 23º`). `documento.pdf` marca 0/41 porque é material didático sem estrutura normativa — não há fronteira para cortar. **11/09/2026:** a medição desse 3/3 era instável (ver §6, achado do desempate por UUID em `index_metrics.py`); a instabilidade era do script, não do índice — corrigida, e o 3/3 agora é reprodutível |
| CHK-3 | 14% dos documentos-pai são fragmentos degenerados | ✅ | 0/48. `_mesclar_degenerados()` funde o resto pequeno no chunk anterior em vez de descartar, e nunca apaga o único chunk de um documento legitimamente curto (coberto por teste) |
| CHK-5 | `nomic-embed-text` sem os prefixos que o modelo exige | ✅ | `PrefixedOllamaEmbeddings` em `llm_client.py`: `search_document:` na indexação, `search_query:` na consulta. Aplicado só quando o modelo é da família nomic |
| ING-1 | Heurística de OCR mede volume, não legibilidade | ✅ | `avaliar_legibilidade()` reprova por lixo tipográfico e por codificação quebrada, não só por volume. **O lixo desapareceu por outra via** — ver §7: a extração nativa passou de `pypdf` para `pdfplumber`, que decodifica corretamente os glifos que o `pypdf` devolvia como `/period.numerator`. A heurística permanece como rede de proteção e está coberta por teste com a amostra real |
| ING-4 | Metadados de auditoria são constantes simuladas | ✅ | `metadata_extractor.py`, determinístico (sem LLM). Validado contra gabarito declarado de antemão: **15/15 campos corretos** nos 3 documentos sintéticos. Quando o texto não permite decidir, o valor é `indeterminado` — trocar constante falsa por outra constante falsa não corrigiria o item |
| ING-9 | Coordenadas geométricas descartadas | ✅ | 107/107 páginas com caixas capturadas. Nativas via `pdfplumber`, escaneadas via `word.geometry` do docTR (que já era calculado e jogado fora). Guardadas em store próprio (`data/coords_store/`), não em metadado — ver §7 |
| *(schema de vigência)* | Vigência temporal (diferencial #2) gravada na mesma reindexação | ✅ | `data_publicacao`, `vigencia_inicio`, `vigencia_fim`, `status_vigencia`, `revogado_por`. No índice atual convivem `vigente`, `revogado` e `indeterminado`, com `revogado_por = "Resolução CFC nº 1.599/2020"` extraído corretamente |

### Revalidação de 11/09/2026 — Onda 0 + Onda 1 sob Python 3.12

Motivo: o runtime foi migrado de 3.14 para 3.12 e o `venv` recriado do zero. Toda a Onda 0 e toda a Onda 1 foram reexecutadas ao vivo (Ollama real, `uvicorn` real, reindexação real) conforme `docs/VALIDATION_PROTOCOL.md`. Ambiente: Python 3.12.10, `langchain_core` 1.6.3, `chromadb` 1.5.9, `torch` 2.14.0+cpu, `pandas` 3.0.5, `pdfplumber` 0.11.10, `tiktoken` 0.14.0.

| Item revalidado | Como | Resultado |
|---|---|---|
| GOV-1 | `.env` conferido + `import` de todo o stack com `-W error::UserWarning` | ✅ `LANGCHAIN_TRACING_V2=false`; o `UserWarning` do Pydantic V1 que o 3.14 emitia não aparece mais |
| GOV-2 | `curl` real contra o servidor: sem cookie, com cookie inválido e com cookie válido | ✅ `/api/chat` e `/api/ingest` → **401** sem cookie e **401** com cookie forjado; `/users/me` → 200 com sessão real (bcrypt + JWT funcionam em 3.12) |
| GOV-3 | `OPTIONS` de origem não autorizada e de origem autorizada | ✅ `http://evil.example.com` → **400**; `http://localhost:5173` → 200 com `allow-credentials: true` |
| ING-3 | PDF sintético de **150 páginas** extraído e fatiado ao vivo | ✅ 150/150 páginas, 150/150 marcadores únicos nos pais, **50/50 acima do antigo limite de 100** |
| PRM-1 | Pergunta real sobre o contrato do corpus | ✅ 4 seções e resposta factualmente correta (`vigência até 31/12/2025`, gabarito do corpus) |
| CTX-4 | `get_all_dataframes()` mockado vazio com rota TABULAR selecionada pela LLM real | ✅ log `TABULAR selecionado sem planilhas carregadas — reclassificando para SEMANTIC` e resposta semântica |
| BUG-PRM-2 | Pergunta sobre norma inexistente (`Resolução CFC nº 9.999/2099`) | ✅ abstenção + `Desvios Materiais: Citação inexistente na base documental fornecida` |
| BUG-BM25-1 | `bm25_preprocess` + recuperação real | ✅ `'CLAUSULA rescisao.'` e `'CLÁUSULA RESCISÃO'` → mesmos tokens; `'clausula rescisao'` sem acento traz o `CONTRATO_045_2024.pdf` no topo |
| BUG-COND-1 | `detect_filename_mention` na pergunta original vs. na reescrita + chat real com histórico | ✅ `"o que diz a pagina 45?"` → arquivo `None`; a reescrita da LLM (`"...do documento..."`) → `documento.pdf`. O filtro obedece à original: as fontes reais vieram de 3 arquivos distintos, nenhum travamento |
| BUG-TAB-1 / BUG-PANDAS-1,2,3 | Pergunta aritmética real sobre `data/structured` | ✅ agente constrói, executa `df2['col1'].sum()` → `4` (correto) usando o dataframe em memória; quando não converge, sai a abstenção em português com `sources: []`, não a string do LangChain |
| BUG-PANDAS-4 | mesma execução | 🟡 reproduzido como documentado — o `llama3.1:8b` ainda se perde entre `df1`/`df2` e estoura o limite de iterações. Sem regressão, sem melhora |
| REC-1, CHK-1, CHK-2, CHK-3, ING-1, ING-4, ING-9, vigência | Reindexação completa em 3.12 + `tools/index_metrics.py` | ✅ métricas idênticas às de 10/09 (ver quadro acima); ING-4 remedido contra o gabarito declarado: **15/15 campos corretos** |
| CHK-5 | `get_embeddings()` real contra o Ollama | ✅ `PrefixedOllamaEmbeddings`, 768 dims, `embed_query` ≠ `embed_documents` para o mesmo texto (o prefixo é de fato aplicado) |
| ING-9 (ponta a ponta) | `localizar_trecho` no índice reconstruído | ✅ trecho real da Cláusula Terceira → 11 palavras / 1 linha; trecho inexistente → 0 caixas |
| Suíte `pytest` | antes e depois da reindexação | ✅ **41 passam, 2 falham** — exatamente as duas falhas pré-existentes de §6, mesma causa. Nenhuma regressão nova |

**Uma inconformidade real foi encontrada e corrigida** (`rank_bm25` ausente) e **duas falhas novas foram encontradas e registradas** (§6). Detalhe abaixo.

### Onda 2 — Precisão factual (❌ não iniciada, depende da Onda 1)

| ID | Item | Status | Nota |
|---|---|---|---|
| REC-2 | Sem limiar de relevância — sistema estruturalmente incapaz de se abster (sempre retorna k=10, mesmo se irrelevante) | ❌ | |
| REC-3 | BM25 usa tokenização `text.split()` — falha com acento/caixa (`"clausula rescisao"` sem acento erra o ranking) | ❌ | Reproduzido e confirmado |
| REC-4 | Detecção de nome de arquivo tem falso positivo (`"resuma o documento"` → filtra em `documento.pdf`) | ❌ | Reproduzido e confirmado |
| REC-5 | I/O bloqueante O(n) por pergunta (235ms medidos com 327 documentos-pai; projeção ~7s com 10k) | ❌ | Onda 3, mas relacionado |
| REC-6/7/8 | Corte por k engole busca híbrida, órfãos alimentam BM25, condição morta em `vector_ops.py:250` | ❌ | |
| CTX-1 | Sem contabilidade de tokens — estouro de `num_ctx` (8192) trunca contexto em silêncio (medido: ~6.839 tokens de entrada só com 4 turnos de histórico) | ❌ | |
| CTX-2 | Histórico reinjetado sem limite, duplicado (usado tanto na condensação quanto nas mensagens) | ❌ | |
| PRM-2 | Política de "aproximação fundamentada vs. abstenção" não é um campo estruturado — depende do LLM "lembrar" de seguir a instrução em prosa | ❌ | O prompt da PRM-1 já pede isso em texto; falta tornar obrigatório/verificável |
| ING-2 | Pré-processamento OpenCV da Fase 2 (binarização, denoise, deskew) nunca foi implementado — `cv2` está nas dependências e nunca é importado | ❌ | |

### Onda 3 — Escala e MVP (❌ não iniciada)

| ID | Item | Status | Nota |
|---|---|---|---|
| GOV-4 | Fase 5 completa (RBAC por metadado, mascaramento NER de CPF/RG, rotina de deleção, log estruturado) | ❌ | Log de reprodutibilidade (diferencial #3) adiantado para a Etapa 2 do roadmap (§5) — não depende do resto da Fase 5 |
| ING-5/6/7 | Página não rastreada em TXT, `time.sleep` artificial na ingestão, path traversal em nome de arquivo | ❌ | Menores, isolados |

### Rastreabilidade visual — requisito funcional formal (❌ não iniciado, movido para prioridade alta em 05/09/2026)

| ID | Item | Status | Nota |
|---|---|---|---|
| ING-9 | Coordenadas geométricas descartadas — bloqueia o highlighting visual da Fase 6 | ✅ **Concluído na Etapa 1 (10/09/2026)** | Nativas via `pdfplumber`, escaneadas reaproveitando `word.geometry` do docTR. Normalizadas em 0..1 e gravadas em `data/coords_store/<arquivo>/<página>.json`. `coord_store.localizar_trecho()` resolve um trecho citado nas caixas correspondentes e `agrupar_em_linhas()` funde em uma faixa por linha — é a entrada que o `PDFViewer.tsx` da Etapa 4 vai consumir. Validado ponta a ponta: o trecho que a LLM citou na resposta sobre a página 33 foi localizado em 19 palavras / 2 linhas, e um trecho inexistente devolveu vazio |
| PRM-3 *(novo)* | Saída do LLM precisa deixar de ser markdown livre e virar JSON estruturado e tipado — cada item de "Desvios Materiais"/"Relação de Evidências" precisa carregar `{arquivo, pagina, coordenadas, trecho_citado, motivo}` para o frontend conseguir desenhar o destaque programaticamente | ❌ | Estende `PRM-1`/`PRM-2`. Corresponde ao `frontend/src/types/audit.d.ts` já previsto no `documentacao_projeto/fase-6...` original, nunca implementado. Agendado para a Etapa 3 (§5), junto com `PRM-2` |
| *(novo)* | Decisão de casca desktop (Tauri) + `DualPaneLayout.tsx` + `PDFViewer.tsx` com `react-pdf`, navegação automática por citação, overlay de destaque de divergência | ❌ | Discutido em sessão de 05/09/2026 — Tauri recomendado sobre Electron (motor WebView2 no Windows já é Chromium, footprint muito menor, mesma capacidade de renderizar `react-pdf`/overlay). Ver Etapa 4 (§5) |

### Diferenciais #1, #4, #5 (❌ não iniciados — são engenharia nova, não correção)

Sem item de auditoria correspondente porque não existiam no sistema original. Ver §5 para desenho de implementação.

---

## 4. Arquitetura real (não a aspiracional do `documentacao_projeto/`)

```
backend/
  api/routes.py          — roteamento SEMANTIC/TABULAR/HYBRID, local e monousuário
  ai_engine/prompts.py    — prompt fiduciário do auditor (PRM-1, religado)
  ai_engine/llm_client.py — cliente Ollama; PrefixedOllamaEmbeddings (CHK-5)
  data_processing/
    ocr_pipeline.py       — extração por página: pdfplumber (nativo) → docTR (ilegível);
                            avaliar_legibilidade (ING-1) + coordenadas das palavras (ING-9)
    chunker.py            — monta os documentos-pai: concatena páginas, fatia em tokens
                            reais com separadores normativos, funde degenerados (CHK-1/2/3)
    metadata_extractor.py — metadados de auditoria + vigência temporal, determinístico (ING-4)
    token_utils.py        — contagem de tokens (tiktoken/cl100k, BPE versionado)
    coord_store.py        — caixas das palavras por arquivo/página; localizar_trecho (ING-9)
    vector_ops.py         — ChromaDB (cosseno, REC-1) + BM25 + híbrida + filtro de página
    pandas_calc.py        — agente Pandas
    file_loaders.py       — leitura de TXT/JSON
  parsers/                — PDFAgent, TXTAgent (herdam de BaseParser; gravação segura de upload)
  tools/                  — scripts operacionais, não são testes:
                            index_metrics.py       (mede o índice contra as metas da Etapa 1)
                            reindex.py             (reindexação completa, exige --limpar)
                            calibrate_tokenizer.py (afere o proxy de tokenização)
                            gerar_corpus_validacao.py (corpus sintético com gabarito)
                            diagnose_langsmith.py  (diagnóstico manual; GOV-1 desligou o tracing)
  tests/                  — pytest (2 testes pré-existentes quebrados — ver §6)

data/
  chromadb_store/         — índice vetorial persistente (recriado na Etapa 1, métrica cosseno)
  parent_store/           — documentos-pai em JSON no disco
  coords_store/           — coordenadas das palavras por arquivo/página (ING-9)
  corpus_validacao/       — PDFs sintéticos com gabarito conhecido (ver §6)
  structured/             — CSV/JSON para o agente Pandas (contém fixtures de teste: test.csv, json.json)
  raw_pdfs/                — PDFs originais indexados

frontend/src/
  pages/App.tsx           — SPA principal (desktop/Electron, sem tela de login)
```

**Decisões de arquitetura em andamento (05/09/2026, ainda não implementadas):**
- **Casca desktop:** Tauri (não Electron). Motivo: no Windows, o WebView2 que o Tauri usa já é Chromium (mantido pelo próprio SO), com a mesma capacidade de renderizar `react-pdf`/`pdf.js` e overlays de destaque que o Chromium embutido do Electron — só que com instalador de poucos MB em vez de 100MB+. Reforça o mesmo argumento de "footprint local mínimo" já usado para justificar Ollama sobre nuvem (§1). Ressalva: se Linux virar requisito sério de distribuição, o Tauri usa WebKitGTK lá (não Chromium) — reavaliar nesse cenário.
- ~~**Extração de coordenadas de texto**~~ — **decidido e implementado em 10/09/2026**: `pdfplumber` (MIT) para páginas nativas, escolhido sobre `PyMuPDF`/`fitz` por licença (AGPL), o que importa para a distribuição desktop da Etapa 4. Para páginas OCR, o `word.geometry` do docTR foi reaproveitado. Ver §7.
- **Saída do LLM:** migrar de markdown livre para JSON estruturado e tipado (ver `PRM-3` acima), para viabilizar o destaque programático no PDF.

**Divergências conhecidas entre o `documentacao_projeto/` (planejamento) e o código real:**
- Fase 1 (PDR) está implementada, mas o tamanho de chunk não bate com a especificação (CHK-1).
- Fase 2 (OCR) está parcial — falta o pré-processamento OpenCV (ING-2).
- Fase 3 (agentes determinísticos) tinha um bug crítico não documentado no roadmap original (BUG-PANDAS-1 a 4), corrigido nesta sessão.
- Fase 4 (prompt) estava **completamente desconectada** do fluxo real até esta sessão (PRM-1) — o prompt em produção era um texto genérico de 5 linhas embutido em `routes.py`.
- Fase 5 (LGPD) e a parte de rastreabilidade visual da Fase 6 seguem não implementadas, como o próprio roadmap já reconhecia.

---

## 5. Roadmap ativo — próximas etapas

Ordem definida por dependência técnica (não é ordem arbitrária — ver justificativa completa nas conversas de 05/09/2026, resumida aqui). **Revisado em 05/09/2026** para incluir a rastreabilidade visual como requisito funcional formal (§1) — isso inseriu uma nova Etapa 4 e deslocou o restante.

| Etapa | Conteúdo | Depende de | Status | Esforço estimado (impl. + validação) |
|---|---|---|---|---|
| 1 | Onda 1 estendida: métrica cosseno (REC-1), chunking em tokens reais + separadores normativos (CHK-1, CHK-2), prefixos de embedding (CHK-5), metadados reais (ING-4), filtro de fragmentos degenerados (CHK-3), heurística de qualidade de OCR (ING-1) **+ schema de vigência temporal (diferencial #2)** **+ captura de coordenadas geométricas (ING-9)** na mesma reindexação/passada de ingestão | Onda 0 (✅) | ✅ **Concluída e validada em 10/09/2026** | realizado: ~1 dia |
| 2 | Log de reprodutibilidade (diferencial #3) | Nada | ❌ Não iniciada | 0,5 dia + 0,5 dia |
| 3 | Onda 2: limiar de relevância + abstenção real (REC-2), 3 estados estruturados (PRM-2), BM25 corrigido (REC-3), correspondência de arquivo (REC-4), orçamento de tokens (CTX-1), histórico limitado (CTX-2), OpenCV (ING-2) **+ saída estruturada em JSON tipado (PRM-3)** | Etapa 1 | ❌ Não iniciada | 2,5–3,5 dias + 1–1,5 dia |
| **4** *(nova)* | **Rastreabilidade visual** (requisito funcional formal, §1): decisão de casca desktop (Tauri), `DualPaneLayout.tsx` + `PDFViewer.tsx` (`react-pdf`), navegação automática + destaque da citação exata ao responder, destaque de divergência com motivo sobreposto no PDF | Etapa 1 (coordenadas) + Etapa 3 (saída estruturada, 3 estados) | ❌ Não iniciada | 5–7 dias + 2–3 dias |
| 5 | Completude (diferencial #1) + Ceticismo ativo/gap detection (diferencial #5) | Etapa 3 | ❌ Não iniciada | 3–4 dias + 1–1,5 dia |
| 6 | Reconciliação em lote (diferencial #4, **agora incluindo comparação documento-vs-documento**, não só planilha-vs-norma) | Etapa 3 + agente Pandas (já corrigido) | ❌ Não iniciada | 3,5–5,5 dias + 1,5–2 dias |
| 7 | Onda 3 remanescente: RBAC, NER, right-to-erasure, índice em memória (REC-5) | Etapa 1 (metadados) | ❌ Não iniciada | 3–5 dias + 1–1,5 dia |

**Total estimado: ~28–40 dias de trabalho efetivo** (implementação + validação ao vivo, não dias corridos) — subiu em relação à estimativa anterior (~19–27 dias) porque a rastreabilidade visual deixou de ser opcional e virou a etapa mais cara do roadmap. A Etapa 7 continua sendo a única que não bloqueia nenhum diferencial nem o requisito visual, e pode ser cortada primeiro se o prazo de novembro apertar. **A Etapa 4 não pode ser cortada** — foi definida como requisito funcional formal, não como diferencial opcional.

---

## 6. Débitos técnicos conhecidos, não relacionados às etapas acima

- `tests/test_chat_refactored.py::test_chat_semantic_route` e `::test_chat_hybrid_route` falham desde antes desta sessão — mockam `get_parent_document_retriever`, mas o código real usa `retrieve_relevant_documents` (refactor anterior não atualizou os mocks). Não corrigido, não é bloqueante, mas deveria ser resolvido antes da Etapa 3 para não mascarar regressões reais em `vector_ops.py`. **Confirmado em 10/09/2026 que a falha é essa mesma**: o teste espera 1 fonte mockada e recebe 10 documentos reais, porque o mock não intercepta o caminho de código que roda.
- `data/structured/` contém fixtures de teste (`test.csv`, `json.json`) misturadas com dados reais — considerar separar antes da Etapa 6 (reconciliação em lote), para não confundir o agente Pandas com dados irrelevantes (ver BUG-PANDAS-4).

### Achados de 11/09/2026 (encontrados na revalidação da Onda 0 + Onda 1 sob Python 3.12)

- 🚨 **`rank_bm25` não estava instalado no venv 3.12 — e nunca esteve declarado em requirements.** ✅ **Corrigido.** O `BM25Retriever` do `langchain_community` depende do pacote `rank_bm25`, que não aparece em `requirements-light.txt` nem em `requirements-heavy.txt`: no venv antigo ele existia por instalação avulsa e se perdeu na recriação do ambiente. O efeito é **silencioso por construção** — `retrieve_relevant_documents` captura a exceção do `EnsembleRetriever` e cai para o `ParentDocumentRetriever`, imprimindo apenas uma linha no console. Ou seja, **toda pergunta feita depois da migração rodou com busca densa pura**, sem a metade lexical (siglas, códigos, números de norma) que o `BUG-BM25-1` tinha acabado de consertar, e sem nenhum sinal para o usuário. Confirmado no log do servidor: 3 ocorrências em 3 perguntas. Corrigido instalando o pacote e **declarando-o em `requirements-heavy.txt` com o motivo escrito**. Revalidado: `'clausula rescisao'` sem acento volta a trazer o `CONTRATO_045_2024.pdf` no topo. *Lição para o roadmap: a degradação silenciosa desse `except` é o mesmo padrão que a Onda 2 (REC-2) precisa eliminar — falha de recuperação tem que ser visível, não virar resposta pior sem aviso.*
- 🚫 **`BUG-CHK-4` (novo, não corrigido): o documento-pai que começa no meio de uma página não recebe o marcador daquela página, e o sistema cita como fonte uma página que o modelo não consegue enxergar.** `chunker.construir_documentos_pai` embute `--- [Documento: X | Página: N] ---` no início de cada página, mas quando o corte cai no meio de uma página o pedaço seguinte começa direto no texto. O metadado é calculado corretamente (o código já trata o caso: *"Chunk que começa antes do primeiro marcador herda a página em que o chunk anterior parou"*), mas o **texto** não. Reproduzido ao vivo: o pai do `EDITAL_PREGAO_12_2024.pdf` com `paginas=4,5,6` começa em `"Art. 14º A fiscalização..."` e contém apenas os marcadores **5** e **6**; perguntado *"o que diz a página 4?"*, o modelo respondeu *"A página 4 do Edital não foi fornecida no contexto"* — **enquanto a API devolvia `EDITAL_PREGAO_12_2024.pdf` página 4 na lista de fontes**. É o mesmo defeito de classe já registrado em §7 (decisão de 10/09/2026 sobre a janela de contexto): *citar fonte que o modelo não leu*. Impacto direto na Etapa 4: a rastreabilidade visual navega pela página da citação, e essa página está certa no metadado e ausente no texto que gerou a resposta. Correção provável: reemitir o cabeçalho da página corrente no topo de todo chunk que não comece com um marcador — muda o texto indexado, portanto exige reindexação e uma passada de validação própria.
- ⚠️ **`BUG-PRM-4` (novo, não corrigido): o modelo às vezes copia uma linha de instrução do prompt para dentro da resposta.** Numa das execuções, a seção "Base Normativa" saiu com a linha `* EVIDÊNCIA DIRETA — a informação está textualmente no contexto. Cite-a e referencie Arquivo e Página.` — que é literalmente a linha 23 de `ai_engine/prompts.py`, não conteúdo do documento. Não reproduziu na execução seguinte com a mesma pergunta (é intermitente, típico de um 8B). Não afeta a correção factual da resposta, mas vaza instrução interna no parecer. Deve desaparecer naturalmente com `PRM-3` (saída em JSON tipado, Etapa 3), onde cada item de evidência passa a ser um campo estruturado em vez de uma linha de markdown livre — se não desaparecer, vira guarda-corpo determinístico como o `BUG-PRM-2`.
- ⚠️ **A métrica CHK-2 do `tools/index_metrics.py` oscilava sem o índice mudar.** ✅ **Corrigido.** O script ordenava os pais de cada arquivo só por `pagina_inicial` para descartar "o primeiro" — mas dois pais podem começar na mesma página (a página de rosto e o corte que ainda cai dentro dela), e o desempate acabava sendo a ordem do `os.listdir`, isto é, o UUID sorteado no `parent_store`. Medido: o **mesmo acervo**, reindexado, deu `3/3` e depois `2/3` no edital **sem um único byte de diferença nos pais**. Corrigido desempatando por `pagina_final`, que é a ordem real do documento. O `3/3` registrado em §3 continua correto e agora é reprodutível. *Uma métrica que muda de valor sem o dado mudar não serve de evidência de nada — e este projeto usa essas métricas exatamente como evidência.*
- ℹ️ **A poluição de `data/raw_pdfs/` pelo `pytest` foi confirmada de novo** (o `test_ingestion.py` grava `test.pdf` no acervo real, débito já registrado abaixo). O arquivo foi removido nas duas vezes; o índice não foi afetado (o PDF de 22 bytes não gera nenhum documento-pai).

### Achados de 10/09/2026 (encontrados durante a Etapa 1, fora do escopo dela)

- 🚨 **Dois PDFs do acervo foram perdidos nesta sessão.** `GOVERNANÇA.pdf` (3,3 MB) e `TERMO DE COMPROMISSO - MG83503 - ...pdf` (164 KB) foram truncados para 0 byte pelo defeito do `BaseParser` descrito em §7, ao rodar a reindexação. `documento.pdf` foi recuperado do histórico do git (commit `4c1404c`, 8.315.833 bytes, íntegro). Os outros dois nunca foram versionados e não estavam na lixeira, no OneDrive nem no File History — **precisam ser repostos manualmente pelo autor** em `data/raw_pdfs/` e reindexados. Os arquivos vazios foram renomeados para `*.PERDIDO-VAZIO` para não passarem por documentos válidos. A causa foi corrigida e está coberta por teste de regressão (`tests/test_base_parser.py`).
- **A suíte de testes escreve na pasta de dados real.** `tests/test_ingestion.py` faz upload de `test.pdf` e o `BaseParser` o grava em `data/raw_pdfs/`, ou seja, rodar `pytest` polui o acervo de auditoria. Deveria apontar para um diretório temporário. Não corrigido.
- **O documento-filho também estava fora da especificação.** A Fase 1 pede filhos de 100–200 tokens; a configuração tinha `CHILD_CHUNK_SIZE=400` — e, como a medida era em caracteres, o filho real era ainda menor. O CHK-1 só apontava o pai. Ajustado para 180 tokens na Etapa 1.
- **CHK-1 atingiu 25/48 (52%) dos pais dentro de 1.500–2.000 tokens, não 100%.** Limite inerente ao material: o empacotamento junta blocos inteiros de página (mediana de 567 tokens em `documento.pdf`), então sobra folga sempre que o próximo bloco não cabe no teto. Medido: teto 1.800 → mediana 1.335 e 36% na faixa; teto 2.000 → mediana 1.505 e 52% na faixa, sem nenhum pai acima do limite superior. Nenhum pai ficou abaixo de 1.500 por defeito de configuração; ficaram por granularidade do documento.
- **`data/raw_pdfs/` contém fixtures antigas** (`pdf.pdf`, `txt.txt`, `json.json`) misturadas ao acervo, mesmo problema já registrado para `data/structured/`.
- **O índice atual contém 3 documentos sintéticos** (`EDITAL_PREGAO_12_2024.pdf`, `CONTRATO_045_2024.pdf`, `RESOLUCAO_CFC_1203_2009.pdf`), gerados por `tools/gerar_corpus_validacao.py` para validar ING-4/CHK-2/vigência contra gabarito conhecido — o acervo real não tem documento com estrutura normativa nem cláusula de vigência. Eles ficam versionados como gerador em `backend/tools/` e como PDF em `data/corpus_validacao/`. **Remover de `data/raw_pdfs/` e reindexar antes de qualquer uso real do sistema.**

---

## 7. Log de decisões

| Data | Decisão | Motivo |
|---|---|---|
| 2026-09-04 | Auditoria completa do pipeline RAG contra `documentacao_projeto/` | Levantar estado real vs. aspiracional |
| 2026-09-05 | Onda 0 (6 correções críticas) implementada e validada ao vivo com Ollama real | Contenção antes de qualquer reindexação |
| 2026-09-05 | Bug do agente Pandas corrigido em 3 iterações (`ValueError` → `agent_scratchpad` → releitura de disco) | Encontrado ao rodar o sistema de verdade, fora do escopo da auditoria estática |
| 2026-09-05 | Definidos os 5 diferenciais do projeto frente a "RAG genérico" | TCC precisa de um argumento defensável de contribuição técnica, não só "fizemos um chatbot com PDF" |
| 2026-09-05 | Roadmap de 6 etapas definido, com diferenciais #2 e #4 sequenciados para não duplicar reindexação | Reindexar duas vezes é caro e arriscado — juntar mudanças de schema de metadados numa única migração |
| 2026-09-05 | Criado este documento (`PROJECT_CONTEXT.md`) + protocolo de validação + skill de verificação | Múltiplos agentes de IA (Claude + Antigravity/Gemini) trabalhando em paralelo precisam de uma fonte de verdade comum, tool-agnostic |
| 2026-09-05 | Definido que o frontend rodará como app desktop (Tauri, não Electron), não como app web acessado por navegador | Requisito de segurança/conformidade — execução local precisa ser literal, não só "servidores rodando em localhost acessados por uma aba" |
| 2026-09-05 | Rastreabilidade visual (navegação + destaque de citação + destaque de divergência com motivo) elevada de "parte final do MVP" para **requisito funcional formal, não cortável** | Decisão explícita do autor: "essa presença visual é muito importante". Reprioriza `ING-9` (Onda 3 → Etapa 1) e cria `PRM-3` (saída estruturada em JSON) como pré-requisitos obrigatórios |
| 2026-09-05 | Diferencial #4 (reconciliação em lote) ampliado para incluir comparação documento-vs-documento, não só planilha-vs-norma | Foi o próprio caso de uso mostrado pelo autor (relatório de auditoria comparado contra um documento-modelo) que revelou essa necessidade |
| 2026-09-06 | Guarda-corpo **determinístico** adotado como padrão quando o comportamento do LLM é crítico para precisão, em vez de confiar em instrução no prompt | Comprovado em teste real: a regra escrita em prosa contra aceitar premissa falsa foi obedecida numa seção da resposta e ignorada em outra pelo `llama3.1:8b`. A verificação em código (`detectar_referencias_nao_evidenciadas`) resolveu de imediato. Padrão a repetir nas próximas etapas |
| 2026-09-06 | Filtros determinísticos (página/arquivo) passam a obedecer à pergunta ORIGINAL do usuário, nunca à reescrita da LLM | A reescrita introduz palavras que o usuário não escreveu e isso fazia documentos desaparecerem silenciosamente do contexto — falha inaceitável em auditoria |
| 2026-09-10 | **A causa do CHK-1 registrada na auditoria estava incompleta.** O gargalo não era só `length_function=len`: era uma página do PDF virar um `Document`, com o splitter rodando por documento. Nenhum pai podia ultrapassar o tamanho de uma página (mediana de página = 776 chars = mediana dos pais), qualquer que fosse o `chunk_size`. Passou-se a concatenar as páginas do arquivo antes do fatiamento, com marcador de página embutido | Sem isso o CHK-1 era insolúvel: ajustar a contagem para tokens mudaria a unidade de medida sem mudar o teto. É também o que a própria Fase 1 pede ao justificar o PDR — "uma cláusula definida no início de um edital pode reger disposições páginas depois" — e cortar no fim da página separava exatamente essas duas partes |
| 2026-09-10 | Extração nativa de PDF migrada de `pypdf` para `pdfplumber` | Resolve dois itens de uma vez: o `pypdf` não expõe posição de texto (ING-9 exigia trocar de qualquer forma) e era ele quem produzia o lixo tipográfico do ING-1 — o `pdfplumber`/`pdfminer.six` decodifica corretamente os mesmos glifos que o `pypdf` devolvia como `/period.numerator`. Escolhido sobre o `PyMuPDF` por licença (MIT vs. AGPL), relevante para a distribuição desktop da Etapa 4 |
| 2026-09-10 | Contagem de tokens via `tiktoken`/`cl100k_base`, com o arquivo BPE versionado em `backend/data_processing/tokenizer_cache/` | O Ollama não expõe endpoint de tokenização e o tokenizador oficial do Llama 3 exigiria conta na Hugging Face. O proxy foi **medido, não suposto** (`tools/calibrate_tokenizer.py`): contra o `prompt_eval_count` real do Ollama, a diferença ficou fixa em 10 tokens de 7 a ~1.000 caracteres — diferença constante ao longo da faixa é envelope do template de chat, não viés proporcional; erro residual < 0,5%. O BPE é versionado porque, sem ele, o tiktoken baixaria da internet no primeiro uso e quebraria a premissa de execução 100% local |
| 2026-09-10 | Coordenadas em store próprio (`data/coords_store/`), não em metadado do documento | O Chroma só aceita metadado escalar, então as caixas teriam de virar string JSON — e o ParentDocumentRetriever copia o metadado do pai para CADA filho. Uma página densa tem ~600 palavras (>40 KB serializados), duplicados em todos os filhos daquele pai. O índice inflaria em ordens de grandeza para carregar dado que a busca nunca consulta, enquanto o visualizador quer exatamente o recorte "caixas do arquivo X, página N" |
| 2026-09-10 | Metadado que não pode ser determinado vira `indeterminado`, nunca um default plausível | O defeito do ING-4 era carimbar constante falsa (`jurisdicao: "BR"`) em todo documento. Substituir por outra constante falsa não corrigiria nada — apenas trocaria o valor da mentira. `indeterminado` é informação verdadeira e é o que a abstenção da Etapa 3 vai poder usar |
| 2026-09-10 | `OLLAMA_NUM_CTX` elevado de 8.192 para 16.384 e o contexto passou a ser cortado no orçamento da janela, com as fontes devolvidas reduzidas às que realmente entraram | Consequência direta do CHK-1, comprovada em execução real: 10 documentos-pai somaram 14.487 tokens, o Ollama truncou o prompt em 8.192 **em silêncio**, e o modelo respondeu que um contrato não existia — enquanto a API devolvia esse mesmo contrato na lista de fontes. Citar fonte que o modelo não leu é pior que devolver menos fontes. Com a janela ajustada, a mesma pergunta passou a ser respondida corretamente. O CTX-1/CTX-2 completo (orçamento e limite de histórico) segue na Etapa 3 |
| 2026-09-10 | `BaseParser` passou a gravar upload via arquivo temporário + `os.replace`, com o nome de arquivo sanitizado | Ele abria o destino em `"wb"` e copiava do stream de origem. Quando origem e destino eram o mesmo arquivo — o caso de qualquer rotina que reprocesse o que está em `DATA_DIR` — o `open` truncava antes da primeira leitura. **Três PDFs do acervo foram destruídos assim durante esta sessão** (ver §6). A sanitização do nome fecha de passagem o vetor de path traversal do ING-7 |
| 2026-09-11 | Padronização do runtime Python em 3.12 (em substituição ao 3.14) e eliminação de import circular em `database.py` | O Python 3.14 emitiu `UserWarning: Core Pydantic V1 functionality isn't compatible with Python 3.14 or greater` no `langchain_core` devido à camada legada de Pydantic v1 usada por partes do langchain_experimental/langchain. As bibliotecas de IA/vetores (`torch`, `python-doctr`, `chromadb`) têm como padrão homologado e estável o Python 3.12. Em `backend/db/database.py`, `import models` foi movido para após `Base = declarative_base()`, resolvendo o risco de `ImportError` por ciclo de importação ao carregar o módulo diretamente |
| 2026-09-11 | Toda dependência de runtime precisa estar **declarada** em `requirements-*.txt`, mesmo quando chega por transitividade ou instalação avulsa | O `rank_bm25` funcionava no venv 3.14 sem nunca ter sido declarado, e sumiu quando o ambiente foi recriado em 3.12. O sistema não quebrou: degradou em silêncio para busca densa pura (§6). Uma dependência não declarada é uma funcionalidade que existe por acidente — e neste projeto o acidente custou a metade lexical da recuperação sem nenhum erro visível |
| 2026-09-11 | Troca de versão de runtime passa a exigir **reindexação de verificação + comparação byte a byte dos documentos-pai**, não só suíte verde | A suíte passou igual antes e depois da migração (41/2) e não detectou nem o `rank_bm25` ausente nem qualquer mudança de ingestão. O que deu garantia real foi reindexar do zero em 3.12 e comparar: 47/48 pais idênticos byte a byte, o 48º diferindo só na parte vinda do OCR. É esse o teste que prova que o pipeline de ingestão é estável entre versões |
| 2026-09-14 | Remoção completa da camada de autenticação, telas de login e cadastro (GOV-2) | Decisão do autor para simplificar o uso do app em ambiente local monousuário (desktop), eliminando atritos de login e simplificando o fluxo direto para o chat/ingestão. |

---

## 8. Changelog

> Toda entrada de código relevante entra aqui, mais recente no topo. Formato: `data — o que mudou — arquivo(s) — por quê`.

- **2026-09-14** — **Remoção completa de telas de login, cadastro e autenticação.** Telas de login e cadastro, guard de rotas, hook de autenticação e tipos de usuário foram excluídos. O frontend inicializa diretamente na interface desktop sem verificações assíncronas de sessão ou spinners de auth. No backend, `api/routes.py` teve a dependência `get_current_user_uuid` removida, o roteador de usuários (`api/user_routes.py`), serviços de segurança/auth (`services/auth.py`, `services/security.py`), modelo e schemas (`models/user.py`, `schemas/user.py`) e os testes de auth guard (`tests/test_auth_guard.py`) foram excluídos, e `tests/conftest.py` foi simplificado.

- **2026-09-11** — **Onda 0 e Onda 1 revalidadas ao vivo sob Python 3.12; 1 regressão da migração corrigida e 2 defeitos novos registrados.** Reexecução completa do `docs/VALIDATION_PROTOCOL.md` depois da troca de runtime: `pytest` (41 passam / 2 falham — as mesmas duas pré-existentes), servidor `uvicorn` real, Ollama real (`llama3.1` + `nomic-embed-text`) e **reindexação do acervo do zero em 3.12**, com as métricas remedidas e preservadas em `data/cache/metrics_PY312.json`. 47 dos 48 documentos-pai saíram byte a byte idênticos aos de 3.14 (o 48º difere em 2 caracteres, e é o que contém as páginas de OCR). Corrigido: **`rank_bm25` ausente do venv novo e nunca declarado em requirements** — a busca híbrida estava caindo em silêncio para densa pura desde a migração (`backend/requirements-heavy.txt`). Corrigido: desempate não determinístico na métrica CHK-2 (`backend/tools/index_metrics.py`), que oscilava entre 3/3 e 2/3 sem o índice mudar. Registrados e **não** corrigidos: `BUG-CHK-4` (pai que começa no meio da página não carrega o marcador daquela página, e o sistema cita como fonte uma página que o modelo não leu) e `BUG-PRM-4` (o modelo às vezes copia uma linha de instrução do prompt para dentro do parecer) — detalhe e evidência em §6. Arquivos alterados: `backend/requirements-heavy.txt`, `backend/tools/index_metrics.py`, `PROJECT_CONTEXT.md`.
- **2026-09-11** — **Ambiente virtual migrado para Python 3.12 e correção de import circular no banco.** Runtime Python migrado de 3.14 para 3.12.10 via launcher oficial do Windows (`py install 3.12`); novo `venv` recriado com Python 3.12 e todas as dependências de `backend/requirements-light.txt` e `backend/requirements-heavy.txt` reinstaladas com sucesso. O aviso `UserWarning: Core Pydantic V1 functionality isn't compatible with Python 3.14 or greater` emitido pelo `langchain_core` foi completamente sanado. Corrigida a ordem de importação em `backend/db/database.py` (`import models` movido para após `Base = declarative_base()`), eliminando potencial `ImportError` de dependência circular. `README.md` atualizado com o requisito de Python 3.11/3.12. Arquivos alterados: `backend/db/database.py`, `README.md`, `PROJECT_CONTEXT.md`.
- **2026-09-10** — **Etapa 1 (Onda 1 estendida) implementada e validada ao vivo.** REC-1 (cosseno), CHK-1 (pai em tokens reais + concatenação entre páginas), CHK-2 (separadores normativos), CHK-3 (fusão de degenerados), CHK-5 (prefixos do nomic), ING-1 (legibilidade + troca de `pypdf` por `pdfplumber`), ING-4 (metadados determinísticos reais), ING-9 (coordenadas) e o schema de vigência temporal. Arquivos novos: `data_processing/token_utils.py`, `metadata_extractor.py`, `coord_store.py`, `tools/{index_metrics,calibrate_tokenizer,reindex,gerar_corpus_validacao}.py`, `tests/{test_chunker,test_contexto,test_base_parser}.py`. Alterados: `chunker.py`, `ocr_pipeline.py`, `vector_ops.py`, `file_loaders.py`, `llm_client.py`, `core/config.py`, `api/routes.py`, `parsers/{pdf,txt}_parser.py`, `parsers/models/base_parser.py`, `tests/test_ocr_pipeline.py`. `backend/test_langsmith.py` movido para `backend/tools/diagnose_langsmith.py` (era coletado pelo pytest e abortava a suíte inteira com `SystemExit` no import). Fora do escopo, corrigido: gravação destrutiva do `BaseParser` (§6) e estouro silencioso da janela de contexto (§7). Suíte: 41 passam, 2 falham — as mesmas duas pré-existentes de §6, nenhuma regressão nova.
- **2026-09-06** — Validação severa de toda a Onda 0 + caça a bugs de precisão. 5 defeitos novos encontrados rodando o sistema de verdade e corrigidos: `BUG-COND-1`, `BUG-COND-2` (`api/routes.py`, `data_processing/vector_ops.py`), `BUG-BM25-1` (`data_processing/vector_ops.py`), `BUG-PRM-2` (`ai_engine/prompts.py`), `BUG-TAB-1` (`data_processing/pandas_calc.py`). ING-3 validado ao vivo com PDF de 120 páginas. Detalhe e evidência de cada um em §3. Regressão: mesmas 2 falhas pré-existentes do `test_chat_refactored.py`, nenhuma nova.
- **2026-09-05** — Roadmap (§5) revisado: nova Etapa 4 "Rastreabilidade Visual" inserida (Tauri + PDFViewer + destaque de citação/divergência), etapas 4–6 renumeradas para 5–7, `ING-9` movido de Onda 3 para Etapa 1, `PRM-3` (saída estruturada) criado e agendado na Etapa 3. Nenhum código alterado — só `PROJECT_CONTEXT.md` (§1, §2, §3, §4, §5, §7).
- **2026-09-05** — Criados `PROJECT_CONTEXT.md`, `docs/VALIDATION_PROTOCOL.md`, `CLAUDE.md`, `AGENTS.md` e a skill `validar-etapa` — para dar continuidade de contexto entre agentes de IA diferentes.
- **2026-09-05** — Corrigido `pandas_calc.py`: `include_df_in_prompt=None`, scaffold `{input}`/`{agent_scratchpad}`, instrução contra releitura de arquivo do disco. Ver BUG-PANDAS-1 a 4 em §3.
- **2026-09-05** — Onda 0 implementada: GOV-1, GOV-2, GOV-3, ING-3, PRM-1, CTX-4 (detalhe completo em §3). Validado ao vivo com Ollama real, registro em `tests/conftest.py` e `tests/test_auth_guard.py` para cobrir GOV-2 na suíte automatizada.
- **2026-09-04** — Auditoria inicial completa do pipeline RAG (documento publicado como artifact, não versionado no repo).
