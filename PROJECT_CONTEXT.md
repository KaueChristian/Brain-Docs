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
| GOV-2 | Autenticação nas rotas `/api` | ✅ | `dependencies=[Depends(get_current_user_uuid)]` em `api/routes.py`; frontend corrigido para enviar `credentials: 'include'` |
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

### Onda 1 — Migração de índice (❌ não iniciada)

| ID | Item | Status | Nota |
|---|---|---|---|
| REC-1 | Métrica de similaridade é L2, deveria ser cosseno | ❌ | `Chroma(...)` sem `collection_metadata={"hnsw:space":"cosine"}`. Confirmado no `chroma.sqlite3`: coleção `audit_documents`, 1.101 vetores, 768 dimensões, sem `space` configurado |
| CHK-1 | Chunk-pai é 4,3× menor que a especificação (347 tokens medidos vs. 1.500–2.000 especificados) | ❌ | `chunker.py` usa `length_function=len` (conta caracteres, não tokens) |
| CHK-2 | Splitter não reconhece estrutura normativa (Art./§/Cláusula) | ❌ | `RecursiveCharacterTextSplitter` com separadores default |
| CHK-3 | 14% dos documentos-pai são fragmentos degenerados (o menor tem 3 caracteres: `"FIM"`) | ❌ | Sem filtro de tamanho mínimo antes de `add_documents` |
| CHK-5 | `nomic-embed-text` usado sem os prefixos `search_document:`/`search_query:` que o modelo exige | ❌ | `OllamaEmbeddings` chamado sem diferenciação de tarefa |
| ING-1 | Heurística de OCR mede volume de texto, não legibilidade — 24,5% do índice de `documento.pdf` é lixo tipográfico (glifos corrompidos da página de sumário) | ❌ | `ocr_pipeline.py:57`: `len(text.strip()) <= 50` não detecta `/period.numerator` etc. |
| ING-4 | Metadados de auditoria são constantes simuladas (`jurisdicao: "BR"`, `ano_fiscal: "2024"`, `tipo_documento: "edital"` fixos em tudo) | ❌ | `chunker.py: inject_audit_metadata` — confirmado nos 1.101 vetores |
| *(novo)* | Schema de vigência temporal (diferencial #2) — a incorporar **na mesma reindexação** desta onda, não depois | ❌ | Ver §5, Etapa 1 |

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
| ING-9 | Coordenadas geométricas descartadas — bloqueia o highlighting visual da Fase 6 | ❌ | **Escopo ampliado em 05/09/2026**: (a) páginas escaneadas via docTR — `word.geometry` já é calculado e descartado, é reaproveitamento; (b) páginas nativas via `pypdf` — não existe coordenada nenhuma hoje, precisa trocar/complementar por `pdfplumber` ou `PyMuPDF` (`fitz`), que retornam posição de palavra/linha. **Movido de "Onda 3 remanescente" para a Etapa 1 do roadmap (§5)** — mesma lógica de "não reindexar duas vezes": já que a Etapa 1 mexe em `ocr_pipeline.py`/`file_loaders.py`/`chunker.py`, captura de coordenadas entra na mesma passada |
| PRM-3 *(novo)* | Saída do LLM precisa deixar de ser markdown livre e virar JSON estruturado e tipado — cada item de "Desvios Materiais"/"Relação de Evidências" precisa carregar `{arquivo, pagina, coordenadas, trecho_citado, motivo}` para o frontend conseguir desenhar o destaque programaticamente | ❌ | Estende `PRM-1`/`PRM-2`. Corresponde ao `frontend/src/types/audit.d.ts` já previsto no `documentacao_projeto/fase-6...` original, nunca implementado. Agendado para a Etapa 3 (§5), junto com `PRM-2` |
| *(novo)* | Decisão de casca desktop (Tauri) + `DualPaneLayout.tsx` + `PDFViewer.tsx` com `react-pdf`, navegação automática por citação, overlay de destaque de divergência | ❌ | Discutido em sessão de 05/09/2026 — Tauri recomendado sobre Electron (motor WebView2 no Windows já é Chromium, footprint muito menor, mesma capacidade de renderizar `react-pdf`/overlay). Ver Etapa 4 (§5) |

### Diferenciais #1, #4, #5 (❌ não iniciados — são engenharia nova, não correção)

Sem item de auditoria correspondente porque não existiam no sistema original. Ver §5 para desenho de implementação.

---

## 4. Arquitetura real (não a aspiracional do `documentacao_projeto/`)

```
backend/
  api/routes.py          — roteamento SEMANTIC/TABULAR/HYBRID, autenticado (GOV-2)
  api/user_routes.py      — auth (login/registro/JWT em cookie httpOnly)
  ai_engine/prompts.py    — prompt fiduciário do auditor (PRM-1, religado)
  ai_engine/llm_client.py — cliente Ollama (LLM + embeddings)
  data_processing/
    ocr_pipeline.py       — OCR condicional pypdf→docTR (heurística de qualidade pendente, ING-1)
    chunker.py            — PDR (chunk pai/filho), metadados simulados (ING-4 pendente)
    vector_ops.py         — ChromaDB + BM25 + busca híbrida + filtro determinístico de página
    pandas_calc.py        — agente Pandas (corrigido nesta sessão — ver bugs avulsos acima)
    file_loaders.py
  services/security.py, services/auth.py — JWT, bcrypt
  parsers/                — PDFAgent, TXTAgent (herdam de BaseParser)
  tests/                  — pytest (2 testes pré-existentes quebrados, não relacionados às correções desta sessão — ver §6)

data/
  chromadb_store/         — índice vetorial persistente (será apagado e reconstruído na Etapa 1)
  parent_store/           — documentos-pai em JSON no disco (idem)
  structured/             — CSV/JSON para o agente Pandas (contém fixtures de teste: test.csv, json.json)
  raw_pdfs/                — PDFs originais indexados

frontend/src/
  pages/App.tsx           — SPA principal (upload + chat), corrigido para enviar cookie (GOV-2)
  pages/Login.tsx, Register.tsx
```

**Decisões de arquitetura em andamento (05/09/2026, ainda não implementadas):**
- **Casca desktop:** Tauri (não Electron). Motivo: no Windows, o WebView2 que o Tauri usa já é Chromium (mantido pelo próprio SO), com a mesma capacidade de renderizar `react-pdf`/`pdf.js` e overlays de destaque que o Chromium embutido do Electron — só que com instalador de poucos MB em vez de 100MB+. Reforça o mesmo argumento de "footprint local mínimo" já usado para justificar Ollama sobre nuvem (§1). Ressalva: se Linux virar requisito sério de distribuição, o Tauri usa WebKitGTK lá (não Chromium) — reavaliar nesse cenário.
- **Extração de coordenadas de texto:** backend precisa adicionar `pdfplumber` ou `PyMuPDF` (`fitz`) para páginas nativas (o `pypdf` atual não retorna posição de texto). Para páginas OCR, reaproveitar `word.geometry` do docTR, hoje descartado.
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
| 1 | Onda 1 estendida: métrica cosseno (REC-1), chunking em tokens reais + separadores normativos (CHK-1, CHK-2), prefixos de embedding (CHK-5), metadados reais (ING-4), filtro de fragmentos degenerados (CHK-3), heurística de qualidade de OCR (ING-1) **+ schema de vigência temporal (diferencial #2)** **+ captura de coordenadas geométricas (ING-9)** na mesma reindexação/passada de ingestão | Onda 0 (✅) | ❌ Não iniciada | 2–3 dias + 1–1,5 dia |
| 2 | Log de reprodutibilidade (diferencial #3) | Nada | ❌ Não iniciada | 0,5 dia + 0,5 dia |
| 3 | Onda 2: limiar de relevância + abstenção real (REC-2), 3 estados estruturados (PRM-2), BM25 corrigido (REC-3), correspondência de arquivo (REC-4), orçamento de tokens (CTX-1), histórico limitado (CTX-2), OpenCV (ING-2) **+ saída estruturada em JSON tipado (PRM-3)** | Etapa 1 | ❌ Não iniciada | 2,5–3,5 dias + 1–1,5 dia |
| **4** *(nova)* | **Rastreabilidade visual** (requisito funcional formal, §1): decisão de casca desktop (Tauri), `DualPaneLayout.tsx` + `PDFViewer.tsx` (`react-pdf`), navegação automática + destaque da citação exata ao responder, destaque de divergência com motivo sobreposto no PDF | Etapa 1 (coordenadas) + Etapa 3 (saída estruturada, 3 estados) | ❌ Não iniciada | 5–7 dias + 2–3 dias |
| 5 | Completude (diferencial #1) + Ceticismo ativo/gap detection (diferencial #5) | Etapa 3 | ❌ Não iniciada | 3–4 dias + 1–1,5 dia |
| 6 | Reconciliação em lote (diferencial #4, **agora incluindo comparação documento-vs-documento**, não só planilha-vs-norma) | Etapa 3 + agente Pandas (já corrigido) | ❌ Não iniciada | 3,5–5,5 dias + 1,5–2 dias |
| 7 | Onda 3 remanescente: RBAC, NER, right-to-erasure, índice em memória (REC-5) | Etapa 1 (metadados) | ❌ Não iniciada | 3–5 dias + 1–1,5 dia |

**Total estimado: ~28–40 dias de trabalho efetivo** (implementação + validação ao vivo, não dias corridos) — subiu em relação à estimativa anterior (~19–27 dias) porque a rastreabilidade visual deixou de ser opcional e virou a etapa mais cara do roadmap. A Etapa 7 continua sendo a única que não bloqueia nenhum diferencial nem o requisito visual, e pode ser cortada primeiro se o prazo de novembro apertar. **A Etapa 4 não pode ser cortada** — foi definida como requisito funcional formal, não como diferencial opcional.

---

## 6. Débitos técnicos conhecidos, não relacionados às etapas acima

- `tests/test_chat_refactored.py::test_chat_semantic_route` e `::test_chat_hybrid_route` falham desde antes desta sessão — mockam `get_parent_document_retriever`, mas o código real usa `retrieve_relevant_documents` (refactor anterior não atualizou os mocks). Não corrigido, não é bloqueante, mas deveria ser resolvido antes da Etapa 3 para não mascarar regressões reais em `vector_ops.py`.
- `data/structured/` contém fixtures de teste (`test.csv`, `json.json`) misturadas com dados reais — considerar separar antes da Etapa 6 (reconciliação em lote), para não confundir o agente Pandas com dados irrelevantes (ver BUG-PANDAS-4).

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

---

## 8. Changelog

> Toda entrada de código relevante entra aqui, mais recente no topo. Formato: `data — o que mudou — arquivo(s) — por quê`.

- **2026-09-06** — Validação severa de toda a Onda 0 + caça a bugs de precisão. 5 defeitos novos encontrados rodando o sistema de verdade e corrigidos: `BUG-COND-1`, `BUG-COND-2` (`api/routes.py`, `data_processing/vector_ops.py`), `BUG-BM25-1` (`data_processing/vector_ops.py`), `BUG-PRM-2` (`ai_engine/prompts.py`), `BUG-TAB-1` (`data_processing/pandas_calc.py`). ING-3 validado ao vivo com PDF de 120 páginas. Detalhe e evidência de cada um em §3. Regressão: mesmas 2 falhas pré-existentes do `test_chat_refactored.py`, nenhuma nova.
- **2026-09-05** — Roadmap (§5) revisado: nova Etapa 4 "Rastreabilidade Visual" inserida (Tauri + PDFViewer + destaque de citação/divergência), etapas 4–6 renumeradas para 5–7, `ING-9` movido de Onda 3 para Etapa 1, `PRM-3` (saída estruturada) criado e agendado na Etapa 3. Nenhum código alterado — só `PROJECT_CONTEXT.md` (§1, §2, §3, §4, §5, §7).
- **2026-09-05** — Criados `PROJECT_CONTEXT.md`, `docs/VALIDATION_PROTOCOL.md`, `CLAUDE.md`, `AGENTS.md` e a skill `validar-etapa` — para dar continuidade de contexto entre agentes de IA diferentes.
- **2026-09-05** — Corrigido `pandas_calc.py`: `include_df_in_prompt=None`, scaffold `{input}`/`{agent_scratchpad}`, instrução contra releitura de arquivo do disco. Ver BUG-PANDAS-1 a 4 em §3.
- **2026-09-05** — Onda 0 implementada: GOV-1, GOV-2, GOV-3, ING-3, PRM-1, CTX-4 (detalhe completo em §3). Validado ao vivo com Ollama real, registro em `tests/conftest.py` e `tests/test_auth_guard.py` para cobrir GOV-2 na suíte automatizada.
- **2026-09-04** — Auditoria inicial completa do pipeline RAG (documento publicado como artifact, não versionado no repo).
