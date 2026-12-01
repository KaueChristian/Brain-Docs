# Roteiro de apresentação por tela — Brain-Docs

Complemento do `ROTEIRO_APRESENTACAO.md` (que segue os slides). Este arquivo segue **o aplicativo funcionando**, tela por tela, na ordem de uma demonstração ao vivo. Estado de referência: **24/11/2026**, 457 testes passando, os 5 diferenciais implementados e validados ao vivo (fonte: `PROJECT_CONTEXT.md` §3).

Cada tela tem quatro partes:

- **O que mostrar**: o roteiro da demonstração, clique a clique.
- **Fala sugerida**: o que dizer, em linguagem de fala.
- **Como funciona por baixo**: stack, divisão de pastas e arquitetura daquela tela.
- **Se perguntarem**: respostas curtas para as dúvidas mais prováveis.

---

## 0. Visão geral — o que sustenta todas as telas

### Arquitetura em uma imagem

```
┌──────────────────────── Electron (casca desktop) ─────────────────────────┐
│ main.ts  → janela, protocolo app://brain-docs, sobe o uvicorn, IPC        │
│ preload.ts → window.electron.{files, dirs, backend} (contextBridge)       │
│ ┌──────────────── Renderer: React 19 + TS + Vite + Tailwind 4 ──────────┐ │
│ │ SideBar · QueryTerminal · Visualizador · Registro · Governança · ...  │ │
│ └───────────────┬───────────────────────────────────────────────────────┘ │
└─────────────────┼─────────────────────────────────────────────────────────┘
        HTTP/JSON + SSE (127.0.0.1:8000)         ↑ JSON em disco por IPC
┌─────────────────▼──────────────────────────┐   (auditorias e conversas)
│ FastAPI (Python 3.12) — monólito em camadas │
│  api/        rotas, roteador, RBAC, recorte │
│  ai_engine/  prompts, parecer, análises     │
│  data_processing/  OCR, chunker, busca,     │
│              Pandas, LGPD, vigência, ...    │
│  core/       configuração, log encadeado    │
└──────┬───────────────┬──────────────────────┘
       │               │
   Ollama local    Disco: ChromaDB (vetores) · parent_store · coords_store
   qwen2.5:7b      raw_pdfs · structured · audit_logs · governance_logs
   nomic-embed
```

### Stack, em uma tabela

| Camada | Tecnologia | Papel |
|---|---|---|
| Casca | **Electron 44** | Janela, acesso a disco, sobe e derruba o backend; roda 100% offline |
| Interface | **React 19 + TypeScript + Vite 8** | SPA com rotas por *hash* (`#/app/:auditoria/:conversa`) |
| Estilo | **Tailwind 4 + shadcn (Base UI)** + `lucide-react` | Componentes copiados para o projeto; cores por tokens (`--primary`, `--border`) |
| Leitor | **react-pdf 11 / pdf.js 6** | PDF em rolagem contínua com destaques desenhados por cima |
| Backend | **FastAPI + Uvicorn**, Python 3.12 | API REST e streaming SSE |
| IA | **Ollama** (`qwen2.5:7b`, `nomic-embed-text`) + **LangChain** | Modelo e embeddings locais; orquestração |
| Índice | **ChromaDB** (cosseno) + **BM25** + parent store em JSON | Busca híbrida, padrão Parent Document Retriever |
| Leitura de PDF | **pdfplumber** (nativo) + **docTR/PyTorch** (OCR) + **OpenCV** | Texto e caixa de cada palavra |
| Cálculo | **Pandas** | Aritmética em código, nunca no modelo |
| Qualidade | **pytest** (457) + roteiros `tools/validar_*.py` | Validação rodando o sistema de verdade |

### A ideia que costura as telas

> **O que o modelo não faz bem, o código faz.** Aritmética, conferência de citação, vigência, varredura exaustiva, anonimização e controle de acesso são código determinístico. O modelo só redige o parecer, e o que ele cita é conferido depois contra o texto lido.

### Ordem e tempo sugeridos (demo)

| # | Tela | Tempo |
|---|---|---|
| 1 | Barra lateral: auditorias, acervo e importação | 1:30 |
| 2 | Conversa: consulta, trilha e parecer em streaming | 2:00 |
| 3 | Leitor de PDF: rastreabilidade visual | 2:00 |
| 4 | Registro: selo, laudo, consultas e verificar acervo | 2:00 |
| 5 | Análises do acervo inteiro (diferenciais #1, #2, #4, #5) | 2:00 |
| 6 | Governança: LGPD e RBAC | 1:30 |
| 7 | Perfil do auditor e Configurações | 1:00 |
| | **Total** | **12:00** |

> Se o tempo apertar, corte nesta ordem: 7, depois a segunda metade da 6, depois a 5. As telas 2, 3 e 4 são o coração. **Aviso prático:** com o modelo local, um parecer leva de 10 s a 2 min conforme a GPU (já medimos de 10 s a 16 min com a VRAM ocupada). Faça a pergunta da demo **antes** de começar a falar da tela 2, ou use um parecer já gravado na conversa.

---

## 1. Barra lateral — auditorias, acervo e importação

### O que mostrar

1. A barra lateral com as **auditorias como pastas** e as conversas dentro de cada uma.
2. Abrir uma auditoria; mostrar o **acervo** dela (lista de documentos).
3. Importar dois arquivos de uma vez: aparece a **fila** ("na fila" / indexando). Cancelar um no meio.
4. Apontar a **pílula de classificação** (público, interno, confidencial, restrito) e o **papel** do documento (referência × examinado).
5. `Ctrl+B` recolhe a barra.

### Fala sugerida

> A unidade de trabalho é a **auditoria**, que funciona como uma pasta de conversas. O ponto importante é que cada auditoria consulta **só o próprio acervo**: um documento de outro cliente não vaza para a resposta. Quando importo arquivos, eles entram numa **fila**, são indexados um por vez e posso cancelar. Cancelar apaga tudo o que já tinha entrado: o índice nunca fica pela metade. Cada documento ganha uma **classificação de sigilo** automática e um **papel**: norma de referência ou documento examinado, que é o que permite comparar um com o outro.

### Como funciona por baixo

- **Divisão:** `features/SideBar.tsx` (lista e importação), `PastaAuditoria.tsx` (a pasta), `useImportacao.ts` (a fila), `ImportacaoEmCurso.tsx`, `DocumentoImportado.tsx` (remoção, pílula RBAC, papel).
- **Persistência da interface:** JSON em `data/user_data/audits/<id>/` (`meta.json`, `docs.json`, `conversas.json`, `conversas/<id>.json`), lido e escrito pelo processo principal por **IPC** (`electron/ipc`, `conversas.ts`). Os ids são validados antes de virar caminho de arquivo.
- **Importação:** o processo principal lê os bytes do disco, a página envia `multipart` para `/api/ingest`. Fila de **um arquivo por vez**, porque o gargalo é OCR e Ollama, que não ganham em paralelo.
- **Pipeline de ingestão (backend):** `parsers/` (um agente por tipo: PDF, TXT, JSON) → `ocr_pipeline` (pdfplumber; página ilegível vai ao docTR, com deskew do OpenCV) → `chunker` (pai–filho: filho de 180 tokens vira vetor, pai de 1.500–2.000 tokens vai ao modelo, cortado em fronteiras de artigo e cláusula) → `metadata_extractor` (tipo, data e **vigência**, por regras, sem LLM) → `ner_masking` (LGPD) → `rbac` (classificação) → ChromaDB + `parent_store` + `coords_store`.
- **Tudo ou nada:** `ingest_control.py` guarda um **diário**; se o app cai no meio, o `lifespan` do backend purga o arquivo incompleto na abertura seguinte. Enquanto indexa, o arquivo fica invisível para a busca.
- **Recorte da auditoria (REC-9):** toda consulta envia a lista de documentos da auditoria; o backend recupera só deles (`escopo_da_requisicao`).

### Se perguntarem

- **PDF escaneado?** Cada página é avaliada (volume de texto, lixo tipográfico); a ilegível vai ao OCR, que também devolve a geometria das palavras.
- **E excluir um documento?** Sai do índice, da cópia do upload, das listas de todas as auditorias e do histórico enviado ao modelo.
- **Por que um arquivo por vez?** OCR e embeddings saturam a GPU; paralelizar só piora e atrapalha o uso da máquina.

---

## 2. Conversa — consulta, trilha e parecer em streaming

### O que mostrar

1. Conversa vazia: as **4 sugestões iniciais** (mudam conforme a área de atuação do perfil).
2. Digitar a pergunta e enviar. Mostrar a **trilha**: roteando → buscando → gerando, com o tempo de cada etapa.
3. O texto chegando em **streaming**.
4. O parecer pronto: as **4 seções** (Parecer · Base Normativa · Desvios Materiais · Relação de Evidências), os selos "Consultados" e o selo de **conferência** em cada citação.
5. Pergunta fora do acervo: o sistema **se abstém** sem chamar o modelo, e diz o motivo.

### Fala sugerida

> Aqui o auditor pergunta em linguagem natural. Antes de o modelo escrever qualquer coisa, o sistema **decide o caminho**: texto, tabela ou os dois. Cada etapa aparece na trilha com o tempo, porque o modelo roda local e leva segundos, então a interface precisa mostrar que está trabalhando. O parecer sai em quatro seções fixas, e cada citação carrega uma marca: **conferido** ou **não localizado**. Isso é código conferindo a saída do modelo contra o texto que ele realmente leu. E se a pergunta está fora do acervo, o sistema responde que não há evidência, em vez de inventar.

### Como funciona por baixo

- **Divisão (frontend):** `features/home/QueryTerminal.tsx` (envio, SSE, rolagem, status), `Composer.tsx`, `MensagensChat.tsx` (balão e cartão do parecer), `TrilhaAuditoria.tsx` + `trilha.ts`, `AnswerMarkdown.tsx` (seções, estados de evidência, marcas de conferência), `ConversaVazia.tsx`.
- **Streaming:** `fetch` + leitura do fluxo **SSE** em `apiService.ts`, com `AbortController` no botão de parar. Eventos: `status`, `token`, `parecer`, `done`, `error`. O hook `useTextoSuave` suaviza as rajadas do Ollama.
- **Fluxo de uma consulta (`api/routes.py`):**
  1. **Condensação** da pergunta com o histórico (saneada; histórico limitado, `api/janela.py`).
  2. **Roteador** com saída estruturada (Pydantic): `SEMANTIC`, `TABULAR` ou `HYBRID`; reserva para `SEMANTIC` se não há planilha.
  3. **Recuperação** (`vector_ops.py`): vetorial (cosseno) + BM25 por pesos iguais; filtros determinísticos por página e por arquivo, usando a **pergunta original**; **limiar de relevância** medido por pai (REC-2) e, se nada passa, **abstenção sem chamar o modelo**.
  4. **Orçamento de tokens:** janela de 16.384 menos reserva de resposta; só o que coube vira fonte citada.
  5. **Guarda-corpo** em código: normas citadas na pergunta e ausentes do contexto viram um alerta imperativo no prompt.
  6. **Síntese** com `qwen2.5:7b`, temperatura 0, saída em **JSON tipado** (`ai_engine/parecer.py`).
  7. **Conferência:** cada citação é procurada no contexto lido; página e arquivo são corrigidos se o modelo errou, e as **coordenadas** do trecho são anexadas.
  8. O parecer conferido chega à tela no fim do stream e é gravado no dossiê.
- **TABULAR:** agente Pandas lê só as planilhas **da auditoria** (REC-9) e filtradas pelo perfil de acesso; a conta é do Python.
- **Três estados de evidência** (direta, aproximada, abstenção) são regras em código (`parecer.py`), não promessa do prompt.

### Se perguntarem

- **Por que JSON e não markdown livre?** Porque o destaque no PDF e a conferência precisam de arquivo, página e trecho como campos, não como texto a interpretar. O markdown das 4 seções é gerado a partir do JSON.
- **O modelo ainda erra?** Sim. Por isso a citação é conferida: página errada é corrigida e vira "referência corrigida"; trecho não achado é marcado como não localizado, sem destaque.
- **Por que o qwen2.5:7b?** Comparação no pipeline real (13 perguntas × 3 repetições): qwen 36/39 contra 27/39 do llama3.1 e 30/39 do gemma3 (que inventou o conteúdo de uma norma inexistente). Cabe numa GPU de 8 GB. Ressalva: corpus sintético, é indicativo.
- **Quanto demora?** 10 s a 2 min em GPU livre. Medimos 1,4 token/s quando a VRAM estava ocupada por outros programas.

---

## 3. Leitor de PDF — rastreabilidade visual

### O que mostrar

1. Fim do parecer: o **leitor abre sozinho** ao lado da conversa, na página certa, com o trecho **destacado em verde** (fundamento).
2. A **nota** colada ao trecho: tipo, motivo e "trecho conferido · página N".
3. Clicar no selo "trecho conferido ↗" de outro item: o leitor pula para ele; usar as setas **↑ ↓** entre trechos, inclusive de um documento para outro.
4. Um **desvio em âmbar** (ex.: norma revogada) com o motivo sobreposto.
5. Zoom, rolagem; reduzir a janela abaixo de 880 px: o leitor cobre a conversa.

### Fala sugerida

> Esta é a tela que responde "como eu sei que isso está no documento?". Quando o parecer chega, o leitor abre sozinho no arquivo, na página e **no trecho exato**, marcado palavra a palavra. Verde é o fundamento; âmbar é um desvio, com o motivo escrito ao lado do trecho, sem eu voltar ao chat. E há uma regra de honestidade: se o sistema **não** localizou o trecho, ele abre a página que o modelo indicou **sem destaque** e avisa. Não afirma o que não sabe.

### Como funciona por baixo

- **Divisão:** `layouts/DualPaneLayout.tsx` (duas colunas, ou sobreposição abaixo de 880 px), `features/visualizador/`: `VisualizadorDocumento.tsx` (cabeçalho, trechos, zoom), `PaginasPdf.tsx` (react-pdf/pdf.js), `MarcasPagina.tsx` (faixas e nota), `marcacoes.ts` (parecer → marcações). Estado em `VisualizadorProvider` (Context).
- **Origem das coordenadas:** na ingestão, o `pdfplumber` (páginas nativas) e o `word.geometry` do docTR (páginas OCR) dão a caixa de cada palavra, normalizada de 0 a 1 e gravada em `coords_store`. Na conferência, `localizar_trecho` casa a citação com a sequência de palavras e devolve as **caixas por linha**.
- **Desenho:** faixas posicionadas em percentual sobre a página, então sobrevivem a zoom e redimensionamento. Só as páginas perto da vista são desenhadas (documento de 97 páginas abre a primeira em ~0,9 s). A **linha de leitura** (22% da altura) é preservada ao redimensionar.
- **Entrega do arquivo:** `GET /api/documents/file?filename=` serve a **mesma cópia** de onde saiu o texto e as coordenadas, com checagem de contenção de caminho, só PDF, `no-store`, e suporte a `Range`.
- **Contrato com o markdown:** `marcacoes.ts` liga cada marcação à linha do item no markdown; fecha na dúvida (sem ligação certa, sem atalho). Coberto por `test_contrato_leitor.py`.
- **Por que pdf.js e não PyMuPDF:** licença. O `pdfplumber` é MIT; o PyMuPDF é AGPL, o que pesa na distribuição desktop.

### Evidência para citar

Cobertura e precisão do destaque **1,000 em 6 de 6 trechos** medidas contra as palavras do PDF; na tela, 32/32 palavras sob a faixa na consulta de vigência.

### Se perguntarem

- **E se o modelo errar a página?** A conferência acha o trecho em outra página e corrige; a nota diz "o modelo indicou a página M".
- **Dá para destacar uma lacuna (algo que não está no documento)?** Não: não há trecho. A lacuna e a citação inexistente ficam só no parecer. É um limite assumido.

---

## 4. Registro — selo, laudo, consultas e verificar acervo

### O que mostrar

1. Sob o parecer: a linha **"Registro"** com o selo **"Registrado · íntegro"** e o painel (quando, quantos trechos de quantos documentos).
2. Botão **Laudo**: o papel de trabalho (pergunta, procedimento, documentos examinados, conclusão, código de verificação). **Salvar PDF**.
3. O **registro de consultas** (ícone no cabeçalho): filtro Todas / Íntegras / Não conferem.
4. **Verificar acervo**: refaz a consulta e responde "Nada mudou" (ou "O acervo mudou").
5. *(opcional, de impacto)* Adulterar um dossiê de teste e mostrar o selo virar **"Registro não confere"**.

### Fala sugerida

> Em auditoria, a resposta só vale se eu consigo provar depois como cheguei nela. Toda consulta grava um **dossiê**: o prompt exato que o modelo recebeu, o **hash de cada trecho** consultado, os parâmetros e a versão do modelo, tudo selado com SHA-256. O selo verde diz que o dossiê continua íntegro. O laudo é isso virado em papel de trabalho, em PDF. E o botão **Verificar acervo** refaz a consulta e mede se o resultado é o mesmo: se um documento mudou desde então, a tela mostra qual seção mudou, palavra por palavra.

### Como funciona por baixo

- **Divisão:** `features/registro/`: `RegistroParecer.tsx` (selo e painel), `Selo.tsx` + `tomSelo.ts` (4 tons), `PapelLaudo.tsx` + `LaudoDialog.tsx` (laudo), `RegistroConsultas.tsx`, `VerificarAcervo.tsx`, `texto.ts` (comparação palavra a palavra), `registro.ts` (leitura do dossiê com cache por sessão).
- **Backend:** `data_processing/reproducibility.py`. Dossiê em `data/audit_logs/<uuid>.json` (+ índice SQLite), com **criação exclusiva e arquivo somente leitura**. O selo SHA-256 cobre **todos os campos** e é conferido em cada leitura.
- **Endpoints:** `GET /api/reproducibility` (lista), `GET .../{id}` (dossiê + `integridade_ok`), `GET .../export` (laudo), `POST .../reexecute` (`mesmo_contexto` ou `acervo_atual`). Dossiê adulterado: reexecução devolve **409**. `query_id` só aceita UUID, o que bloqueia *path traversal*.
- **Salvar PDF:** o processo principal chama `webContents.printToPDF` com CSS de impressão que mostra só o laudo, em A4 e tema claro.
- **Achado real que vale contar:** reexecutar com o mesmo prompt dava resultado diferente do original, mesmo com temperatura 0. A causa era o **cache de prefixo (KV) do Ollama**. A correção descarta o cache antes de reenviar. Resultado: **"Nada mudou" em 7 de 7** verificações.

### Se perguntarem

- **Isso é determinismo de verdade?** Medido numa pergunta, numa máquina; é evidência, não garantia geral. Para consultas tabulares o resultado é "aproximado" (o agente redige diferente, mas o número é o mesmo).
- **O dossiê guarda dado pessoal?** Guarda o texto lido, já anonimizado quando a anonimização está ligada; e pode ser apagado no Direito ao Esquecimento (tela 6).

---

## 5. Análises do acervo inteiro — os diferenciais na conversa

Não são telas separadas: são **perguntas** que o sistema reconhece e trata de outro jeito. Vale uma demonstração por diferencial, cada uma com **uma pergunta pronta**.

| Diferencial | Pergunta de demo (exemplo) | O que aparece |
|---|---|---|
| **#1 Completude** | "Liste **todas** as cláusulas sobre fiscalização." | Cada ocorrência com página e destaque verde, documentos **sem** ocorrência e o que não foi varrido |
| **#2 Vigência** | "Qual a norma aplicável em 2015?" (com data de referência) | Norma revogada como **desvio em âmbar**, com a frase do documento que prova a revogação |
| **#4 Reconciliação** | "Confira os pagamentos da planilha contra o contrato." | Regras extraídas do texto, aplicadas pelo código a **todas** as linhas, relatório de divergências |
| **#5 Ceticismo** | "O examinado atende a tudo o que a norma exige?" | Cada exigência da referência avaliada; o que **não** está evidenciado vira lacuna |

### Fala sugerida

> Um chat comum responde ao que foi perguntado e para na busca por similaridade. Aqui, quando o auditor pede "**todas** as cláusulas", o sistema não faz top-10: o código **lê toda unidade de todo documento** e lista cada ocorrência. Quando a pergunta tem data, ele sabe que uma resolução estava em vigor em 2015 e não estava em 2021, e diz de qual frase tirou isso. E quando é uma planilha contra uma norma, o modelo só **extrai a regra do texto**; quem confere as 25 mil linhas é o Pandas.

### Como funciona por baixo

- **Reconhecimento:** `ai_engine/analises.py` identifica a análise **na pergunta original**; quem executa é código: `completude.py`, `exigencias.py`, `reconciliacao.py`, `vigencia.py` / `vigencia_acervo.py`, sobre `unidades.py` (documento remontado em artigo, cláusula e seção) e `papeis.py` (referência × examinado).
- **Divisão de trabalho:** o código acha e calcula; o modelo julga e redige; depois `aplicar_analise` **confere a saída do modelo**. O julgamento do #5 acertou **8/8** contra o gabarito.
- **Vigência:** calculada **na consulta**, contra uma data de referência (da pergunta, do cliente ou hoje). Se a norma que substituiu a revogada está no acervo, ela entra no contexto no lugar dela.
- **Medido:** os 20 artigos de fiscalização saem todos na varredura; a busca comum devolve no máximo 10. Benchmark pesado: PDF de 58 páginas × CSV de 25.000 linhas.

### Se perguntarem

- **Por que não deixar o modelo comparar?** Aritmética e cobertura exaustiva são onde LLM falha; fazer em código torna o resultado repetível e conferível.
- **Limites?** A ausência (algo que o examinado não evidencia) não tem trecho para destacar no PDF; fica só no parecer.

---

## 6. Governança — LGPD e controle de acesso

### O que mostrar

1. Botão do painel de governança. Aba **Acesso & LGPD**: trocar o perfil (leitor → auditor sênior) e ver o badge **`RBAC · Leitor`** no cabeçalho da conversa.
2. Com perfil `leitor`, clicar num PDF confidencial: tela **"Acesso restrito pelo perfil atual"**.
3. Na barra lateral, mudar a **pílula** de um documento de confidencial para público: o acesso muda **sem reindexar**.
4. Aba **Direito ao esquecimento**: eliminar um documento e mostrar o **certificado SHA-256** e o "zero resíduo".
5. Aba **Log de governança**: selo **"Cadeia SHA-256 íntegra"** com os eventos.

### Fala sugerida

> O público-alvo trabalha com dados sigilosos, então governança não é enfeite. Na ingestão, CPF, RG, e-mail, telefone e nomes de pessoas são **trocados por pseudônimos** antes de virar vetor ou ir para o disco, e o PDF continua destacável porque as caixas geométricas são preservadas. Cada documento recebe um nível de sigilo, e o perfil ativo decide o que o sistema **enxerga**: o filtro está dentro da busca, não só na tela. Se o titular pedir, o **Direito ao Esquecimento** apaga o documento de todos os armazenamentos, confirma que não sobrou resíduo e emite um certificado. Tudo fica num log em cadeia: adulterar uma linha quebra a verificação.

### Como funciona por baixo

- **Divisão (frontend):** `features/governanca/PainelGovernancaDialog.tsx` (3 abas), `context/PerfilAcessoProvider.tsx` (perfil em `localStorage`), pílula em `DocumentoImportado.tsx`, tela de 403 em `PaginasPdf.tsx`.
- **LGPD (`ner_masking.py`):** **determinístico, 100% local, sem spaCy**. CPF formatado e não formatado unificados sob o mesmo pseudônimo (`[CPF_OCULTO_1]`), com propagação entre páginas. Preserva CNPJ, normas, valores e datas (0 falso positivo no corpus). Achado real: o modelo lia `[CPF_OCULTO_1]` como "dado omitido"; a correção foi um bloco de prompt condicional, de custo zero quando não há pseudônimos.
- **RBAC (`rbac.py`):** níveis `publico` < `interno` < `confidencial` < `restrito`; perfis `leitor`, `auditor_junior`, `auditor_senior`, `administrador`. **Fail-closed:** documento sem classificação é tratado como `restrito`. O filtro é **nativo** no ChromaDB (`where nivel_acesso $in`), no BM25, no Pandas, nas análises e no leitor (**HTTP 403** + evento de auditoria). Reclassificar não reindexa: atualiza metadados no lugar.
- **Esquecimento (`erasure.py`):** purga ChromaDB, `parent_store`, `coords_store`, arquivos, diário e (opcional) dossiês; checa zero resíduo; certificado SHA-256.
- **Log (`core/audit_logger.py`):** JSON Lines com `seq`, `prev_hash` e `entry_hash`; editar, apagar ou reordenar é detectado. Nunca guarda PII cru.
- **Escala:** índice em memória sincronizado por `st_mtime_ns`: listar arquivos de **32 ms para 0,017 ms** (1.836×); busca por página 386×. Órfãos entre os armazenamentos são detectados e purgados (`reconcile-orphans`).
- **Decisão de projeto:** **sem login e sem JWT**. É app desktop monousuário; o "perfil" é o papel ativo, não autenticação. É uma adaptação deliberada, não uma lacuna esquecida.

### Se perguntarem

- **O RBAC é segurança de verdade?** Para o modelo de ameaça do projeto (máquina do auditor), é controle de **visibilidade** dentro do app. Não substitui criptografia em repouso nem login multiusuário; está nos limites registrados.
- **NER por regras não perde nomes?** Perde: só mascara nome em contexto de qualificação civil. É o preço de ser determinístico e sem falso positivo em PJ, órgão e norma.

---

## 7. Perfil do auditor e Configurações

### O que mostrar

1. **Perfil:** nome, cargo, registro profissional, organização, **área de atuação** e foco. Salvar: o rodapé e as **sugestões da conversa vazia** mudam na hora; o cabeçalho do laudo em PDF sai com essas credenciais.
2. **Configurações**, 3 abas:
   - *Funcionamento & IA*: modelo (só os realmente instalados no Ollama), **rigor da busca** (Rigoroso / Calibrado / Abrangente), janela de contexto.
   - *Ingestão & Privacidade*: liga e desliga a anonimização LGPD, nível padrão de sigilo, pré-processamento do OCR.
   - *Interface & Fluxo*: tema claro/escuro/sistema, abertura automática do leitor, **data de referência padrão** (badge `Ref · DD/MM/AAAA` no cabeçalho).
3. **Restaurar padrões calibrados.**

### Fala sugerida

> O auditor adapta a ferramenta ao trabalho dele. A **área de atuação** muda o tom e o foco do parecer, mas há uma salvaguarda: nada disso pode sobrepor as regras de evidência. O **rigor** da busca troca o limiar de relevância: rigoroso abstém mais, abrangente traz mais trechos. E a **data de referência** alimenta o diferencial de vigência. Tudo é persistido e **registrado no log de governança**, então até mudar uma configuração deixa rastro.

### Como funciona por baixo

- **Divisão:** `features/perfil/PerfilDialog.tsx`, `features/configuracoes/ConfiguracoesDialog.tsx`, `context/PreferenciasProvider.tsx` (perfil em `general.json` + `/api/settings`; preferências de fluxo em `localStorage`), `ThemeProvider.tsx`.
- **Backend:** `core/runtime_settings.py`; `GET/PATCH /api/settings` e `POST /api/settings/reset`; JSON em `data/runtime_settings.json`, **gravação atômica**, auditada (`SETTINGS_UPDATED` / `SETTINGS_RESET`).
- **Prompt:** `_bloco_perfil_operacao` entra **só se o perfil não é o padrão**: no padrão o prompt é **byte a byte idêntico** ao calibrado, com custo zero de tokens.
- **Rigor:** muda `RELEVANCE_MIN_SCORE` (0,92 / 0,87 calibrado / 0,78), medido no acervo real (`tools/calibrar_relevancia.py`).
- **Tema:** tokens de design em `App.css`; o escuro é um bloco `.dark` que só troca valores. Transição com View Transitions API (320 ms); respeita movimento reduzido. Três fontes empacotadas, nenhuma carregada da internet.
- **Defeito real achado ao vivo:** `setForm({...form})` perdia a primeira alteração quando dois controles mudavam no mesmo ciclo de render; corrigido com *updater* funcional.

### Se perguntarem

- **Mudar o modelo quebra a reprodutibilidade?** Não: o **digest** do modelo vai no dossiê, então a verificação acusa a diferença.

---

## 8. Como foi construído e validado (para a pergunta "como vocês trabalharam?")

- **Desenvolvimento:** em paralelo com mais de um agente de IA (Claude Code e Antigravity/Gemini), coordenados por um documento único, `PROJECT_CONTEXT.md`, que registra estado real, decisões e evidência de cada item.
- **Regra de aceite:** nenhuma etapa é "concluída" sem rodar o sistema de verdade: Ollama real, `uvicorn` real e o **Electron empacotado dirigido por script (CDP)** com pastas isoladas (`docs/VALIDATION_PROTOCOL.md`).
- **Testes que testam os testes:** *mutation testing* manual. Na Etapa 7, **9 de 9** defeitos injetados foram pegos pela suíte; na Etapa 4, 6 de 6.
- **Números:** 457 testes passando; benchmark pesado com PDF de 58 páginas × CSV de 25.000 linhas e bateria de 12 riscos de apresentação (`tools/validar_riscos_tcc.py`).
- **Honestidade sobre os limites** (cite você mesmo antes que perguntem): corpus de validação sintético e pequeno; velocidade depende da GPU; sem instalador `.exe` ainda; Ollama é pré-requisito manual; RBAC é controle de visibilidade num app monousuário; lacuna e citação inexistente não têm destaque no PDF.

---

## Cola rápida — perguntas transversais

| Pergunta | Resposta curta |
|---|---|
| Por que local? | Os documentos são sigilosos; nada sai da máquina (modelo, embeddings e índice locais; a API só escuta em `127.0.0.1`). |
| Diferença para ChatGPT com PDF? | Completude exaustiva, vigência, reconciliação em lote, ceticismo ativo, dossiê selado e destaque no PDF. Chat genérico não garante nenhum deles. |
| Como evitam alucinação? | Não eliminamos; **reduzimos e tornamos verificável**: conta em código, citação conferida, abstenção sem evidência, temperatura 0. |
| Por que Electron e não Tauri? | Tauri estava no plano; o Electron ficou: o backend Python é o grosso do pacote, então o ganho de tamanho sumiu, e o leitor roda igual nas duas. Decisão registrada em 11/11. |
| Por que monólito e não microsserviços? | Desktop monousuário: um processo simples de empacotar e de rodar offline. |
| Por que PDR? | Busca em trechos pequenos (precisão), entrega do bloco grande (contexto). Mediana do pai foi de 217 para 1.505 tokens. |
| Por que busca híbrida? | Vetorial acha sentido; BM25 acha número de norma e sigla. |
| Já tem instalador? | Não. O app abre de um clique e sobe o próprio backend; PyInstaller + electron-builder e a detecção do Ollama são o próximo passo. |
